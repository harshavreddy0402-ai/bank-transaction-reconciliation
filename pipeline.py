"""Incremental transaction/settlement ingestion and SQL reconciliation."""
import argparse
import csv
import hashlib
import json
import re
import sqlite3
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FIELDS = {"transaction_id", "updated_at", "amount", "currency"}


def parse_event(payload):
    if set(payload) != FIELDS or any(not isinstance(x, str) for x in payload.values()):
        raise ValueError("INVALID_COLUMNS")
    txid = payload["transaction_id"].strip().upper()
    if not re.fullmatch(r"[A-Z0-9-]{1,40}", txid):
        raise ValueError("INVALID_TRANSACTION_ID")
    stamp = payload["updated_at"].strip()
    try:
        dt = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            raise ValueError
        stamp = dt.astimezone(timezone.utc).isoformat(timespec="microseconds")
    except ValueError:
        raise ValueError("INVALID_TIMESTAMP") from None
    amount = payload["amount"].strip()
    if not re.fullmatch(r"[0-9]{1,12}(\.[0-9]{1,2})?", amount):
        raise ValueError("INVALID_AMOUNT")
    cents = int(Decimal(amount) * 100)
    if cents <= 0:
        raise ValueError("INVALID_AMOUNT")
    currency = payload["currency"].strip().upper()
    if currency not in {"USD", "EUR", "GBP", "CAD"}:
        raise ValueError("UNSUPPORTED_CURRENCY")
    return txid, stamp, cents, currency


def load_feed(conn, path, source):
    inserted = duplicates = rejected = 0
    with open(path, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if set(reader.fieldnames or []) != FIELDS:
            raise ValueError(f"Invalid feed header: {path}")
        for row in reader:
            # Keep malformed rows safely even when DictReader has extra columns.
            payload = {str(k): v for k, v in row.items()}
            raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
            fingerprint = hashlib.sha256(raw.encode("utf-8")).hexdigest()
            result = conn.execute(
                "INSERT OR IGNORE INTO raw_event VALUES (?, ?, ?)",
                (source, fingerprint, raw),
            )
            if result.rowcount == 0:
                duplicates += 1
                continue
            inserted += 1
            try:
                txid, stamp, cents, currency = parse_event(payload)
            except ValueError as exc:
                conn.execute("INSERT INTO rejected_event VALUES (?, ?, ?)", (source, fingerprint, str(exc)))
                rejected += 1
                continue
            # Stable tie-breaker means final state is independent of arrival order.
            conn.execute("""
                INSERT INTO current_event(source,transaction_id,updated_at,amount_cents,currency,fingerprint)
                VALUES(?,?,?,?,?,?)
                ON CONFLICT(source,transaction_id) DO UPDATE SET
                    updated_at=excluded.updated_at, amount_cents=excluded.amount_cents,
                    currency=excluded.currency, fingerprint=excluded.fingerprint
                WHERE (excluded.updated_at, excluded.fingerprint) >
                      (current_event.updated_at, current_event.fingerprint)
            """, (source, txid, stamp, cents, currency, fingerprint))
    return inserted, duplicates, rejected


def run(database, transactions, settlements):
    conn = sqlite3.connect(database)
    try:
        conn.executescript((ROOT / "schema.sql").read_text())
        with conn:
            a = load_feed(conn, transactions, "transaction")
            b = load_feed(conn, settlements, "settlement")
            metrics = dict(zip(("new_events", "duplicate_events", "rejected_events"), (x+y for x, y in zip(a,b))))
            metrics["reconciliation_rows"] = conn.execute("SELECT COUNT(*) FROM reconciliation").fetchone()[0]
            conn.execute(
                "INSERT INTO ingestion_audit(new_events,duplicate_events,rejected_events,reconciliation_rows) VALUES (?,?,?,?)",
                tuple(metrics.values()),
            )
        conn.row_factory = sqlite3.Row
        results = [dict(row) for row in conn.execute("SELECT * FROM reconciliation ORDER BY transaction_id")]
        return metrics, results
    finally:
        conn.close()


def export_csv(rows, path):
    columns = ("transaction_id", "transaction_cents", "settlement_cents", "transaction_currency",
               "settlement_currency", "status", "difference_cents")
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default="reconciliation.db")
    parser.add_argument("--transactions", default="transactions.csv")
    parser.add_argument("--settlements", default="settlements.csv")
    parser.add_argument("--output", default="reconciliation_output.csv")
    args = parser.parse_args()
    metrics, rows = run(args.db, args.transactions, args.settlements)
    export_csv(rows, args.output)
    print(json.dumps(metrics, indent=2))

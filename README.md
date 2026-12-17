# Bank Transaction Reconciliation and Data Quality

## Settlement exposure

Open [Settlement exposure](http://127.0.0.1:8772/?page=analysis) after starting the portal below.
Gross gaps cannot cancel each other out. Missing records are shown separately. Currency conflicts are excluded. The chart summarizes the snapshot; filters narrow the table and CSV export.
Run `python3 -m unittest test_decisions test_key_audit` for regression checks.

## Investigate record quality

Run `python3 portal.py` and open [Key audit](http://127.0.0.1:8772/?page=audit).
The portal uses the generated report if present, otherwise the checked-in sample. The source filename appears in the header. The audit checks **transaction_id** in the records snapshot, not the entire upstream history.
Open **Replay lab** to compare a retry, a conflicting update and an incomplete key without changing source data.
Run `python3 -m unittest test_key_audit` to verify the rules.

```mermaid
flowchart LR
    A[records snapshot] --> B{Complete key?}
    B -->|No| C[Missing key]
    B -->|Yes| D{Seen before?}
    D -->|No| E[Keep reference]
    D -->|Yes| F[Compare fields]
    F --> G[Replay or conflict]
```

An independent, AI-assisted portfolio demonstration of incremental batch ingestion, validation, reconciliation and audit reporting. It uses entirely synthetic banking records; it is not employer code or a production financial controls system.

## Problem

A banking operations team needs to compare transaction records against settlement confirmations, detect discrepancies, and retain source-level evidence for investigation. Re-uploading a batch must not duplicate financial records.

```mermaid
flowchart LR
    A[Transaction CSV] --> C[Raw events]
    B[Settlement CSV] --> C
    C --> D[Validate and fingerprint]
    D -->|Invalid| Q[Rejected events]
    D -->|Valid| E[Latest valid record per source]
    E --> F[SQL reconciliation view]
    F --> G[Exceptions and matched records]
    D --> H[Ingestion audit]
```

## What it demonstrates

- Python CSV ingestion and schema checks
- SHA-256 fingerprints and replay-safe inserts
- SQLite SQL constraints, UPSERT, joins and transactions
- Late corrections and deterministic version selection
- Integer-cent monetary arithmetic (no floating-point rounding)
- Source lineage, exception isolation and batch audit metrics

## Run it

Python 3.10+; no third-party dependencies.

```bash
python pipeline.py
python -m unittest -v
```

The pipeline creates a local SQLite database and a CSV reconciliation report. Both are generated artifacts and ignored by Git. Run it a second time to see duplicate events counted instead of reinserted.

## Verified sample output

The included 15 input rows contain one exact duplicate and three unique rejected records. Eleven unique valid events represent six current business transaction IDs after corrections and matching across both feeds.

| Transaction | Result | Difference |
|---|---|---:|
| TX100 | MATCHED | $0.00 |
| TX101 | MATCHED (corrected amount) | $0.00 |
| TX102 | AMOUNT_MISMATCH | -$2.50 |
| TX103 | MISSING_SETTLEMENT | N/A |
| TX104 | CURRENCY_MISMATCH | N/A |
| TX200 | MISSING_TRANSACTION | N/A |

The difference is settlement minus transaction, and is never calculated across currencies. See [sample report](sample_reconciliation.csv).

## Data model

| Object | Grain |
|---|---|
| raw_event | Unique raw payload per source, keyed by fingerprint |
| rejected_event | Invalid raw event and reason |
| current_event | Latest valid version per source and transaction ID |
| reconciliation | One row per distinct transaction ID |
| ingestion_audit | One row per committed ingestion run |

The input contract requires a transaction ID, timezone-aware timestamp, positive money amount (no more than two decimals), and one of four supported demonstration currencies. The code retains the unmodified payload. A tie at an identical timestamp is resolved using a stable fingerprint.

## Design tradeoffs and production considerations

A single SQLite database and atomic transaction suit this local demo. A real system would use secured storage, stronger identity and currency reference data, a conflict-handling policy, observability, managed orchestration, access control and retention rules. The example does not model fees, partial settlements, currency conversion, reversals, or regulatory reporting. Invalid corrections therefore never overwrite the last valid record.

Review and execute the project before discussing it in interviews. All results here are synthetic demonstration outcomes, not employment achievements.

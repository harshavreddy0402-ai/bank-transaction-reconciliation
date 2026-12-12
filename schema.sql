PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS raw_event (
    source TEXT NOT NULL CHECK(source IN ('transaction','settlement')),
    fingerprint TEXT NOT NULL,
    payload TEXT NOT NULL,
    PRIMARY KEY (source, fingerprint)
);
CREATE TABLE IF NOT EXISTS rejected_event (
    source TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    reason TEXT NOT NULL,
    PRIMARY KEY (source, fingerprint),
    FOREIGN KEY (source, fingerprint) REFERENCES raw_event(source, fingerprint)
);
CREATE TABLE IF NOT EXISTS current_event (
    source TEXT NOT NULL,
    transaction_id TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    amount_cents INTEGER NOT NULL CHECK(amount_cents > 0),
    currency TEXT NOT NULL CHECK(length(currency)=3),
    fingerprint TEXT NOT NULL,
    PRIMARY KEY (source, transaction_id),
    FOREIGN KEY (source, fingerprint) REFERENCES raw_event(source, fingerprint)
);
CREATE TABLE IF NOT EXISTS ingestion_audit (
    run_id INTEGER PRIMARY KEY,
    run_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    new_events INTEGER NOT NULL,
    duplicate_events INTEGER NOT NULL,
    rejected_events INTEGER NOT NULL,
    reconciliation_rows INTEGER NOT NULL
);
CREATE VIEW IF NOT EXISTS reconciliation AS
WITH ids AS (
    SELECT DISTINCT transaction_id FROM current_event
)
SELECT i.transaction_id,
       t.amount_cents AS transaction_cents,
       s.amount_cents AS settlement_cents,
       t.currency AS transaction_currency,
       s.currency AS settlement_currency,
       CASE
         WHEN t.transaction_id IS NULL THEN 'MISSING_TRANSACTION'
         WHEN s.transaction_id IS NULL THEN 'MISSING_SETTLEMENT'
         WHEN t.currency <> s.currency THEN 'CURRENCY_MISMATCH'
         WHEN t.amount_cents <> s.amount_cents THEN 'AMOUNT_MISMATCH'
         ELSE 'MATCHED'
       END AS status,
       CASE WHEN t.currency=s.currency THEN s.amount_cents-t.amount_cents END AS difference_cents
FROM ids i
LEFT JOIN current_event t ON t.transaction_id=i.transaction_id AND t.source='transaction'
LEFT JOIN current_event s ON s.transaction_id=i.transaction_id AND s.source='settlement';

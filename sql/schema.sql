-- schema.sql  (SQLite)  Star schema: 1 fact + 3 dimensions
PRAGMA foreign_keys = ON;   -- SQLite does NOT enforce FKs unless this is on (per connection)

DROP VIEW  IF EXISTS vw_monthly_category_spend;
DROP TABLE IF EXISTS fact_transactions;
DROP TABLE IF EXISTS dim_budget;
DROP TABLE IF EXISTS dim_payment_mode;
DROP TABLE IF EXISTS dim_category;

CREATE TABLE dim_category (
    category_id    INTEGER PRIMARY KEY,
    category_name  TEXT    NOT NULL UNIQUE,
    category_group TEXT    NOT NULL,
    is_essential   INTEGER NOT NULL CHECK (is_essential IN (0,1))
);

CREATE TABLE dim_payment_mode (
    payment_mode_id INTEGER PRIMARY KEY,
    mode_name       TEXT NOT NULL UNIQUE,
    mode_type       TEXT NOT NULL CHECK (mode_type IN ('Digital','Card','Cash'))
);

CREATE TABLE dim_budget (
    budget_id     INTEGER PRIMARY KEY,
    category_id   INTEGER NOT NULL,
    budget_month  TEXT    NOT NULL CHECK (budget_month GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]'),
    budget_amount REAL    NOT NULL CHECK (budget_amount > 0),
    UNIQUE (category_id, budget_month),
    FOREIGN KEY (category_id) REFERENCES dim_category (category_id)
);

CREATE TABLE fact_transactions (
    txn_id            TEXT    PRIMARY KEY,
    txn_date          TEXT    NOT NULL CHECK (txn_date GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]'),
    category_id       INTEGER NOT NULL,
    payment_mode_id   INTEGER NOT NULL,
    merchant          TEXT    NOT NULL,
    txn_type          TEXT    NOT NULL CHECK (txn_type IN ('Expense','Refund')),
    amount            REAL    NOT NULL CHECK (amount > 0),
    net_amount        REAL    NOT NULL,
    date_imputed      INTEGER NOT NULL DEFAULT 0 CHECK (date_imputed IN (0,1)),
    category_inferred INTEGER NOT NULL DEFAULT 0 CHECK (category_inferred IN (0,1)),
    CHECK ((txn_type = 'Expense' AND net_amount =  amount) OR
           (txn_type = 'Refund'  AND net_amount = -amount)),
    FOREIGN KEY (category_id)     REFERENCES dim_category (category_id),
    FOREIGN KEY (payment_mode_id) REFERENCES dim_payment_mode (payment_mode_id)
);

CREATE INDEX idx_fact_date     ON fact_transactions (txn_date);
CREATE INDEX idx_fact_category ON fact_transactions (category_id);

-- Helper view: net spend per category per month (used by budget queries)
CREATE VIEW vw_monthly_category_spend AS
SELECT strftime('%Y-%m', txn_date) AS month,      -- ORACLE: TO_CHAR(txn_date,'YYYY-MM')
       category_id,
       ROUND(SUM(net_amount), 2)   AS net_spend
FROM   fact_transactions
GROUP  BY strftime('%Y-%m', txn_date), category_id;

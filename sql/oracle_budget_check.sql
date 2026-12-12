-- oracle_budget_check.sql  (Oracle 12c+; NOT run in SQLite - test in Oracle Live SQL / XE)
-- Oracle DDL differences vs SQLite schema.sql:
--   INTEGER/REAL/TEXT -> NUMBER(10) / NUMBER(12,2) / VARCHAR2(n);  txn_date TEXT -> DATE
--   budget_month CHAR(7) 'YYYY-MM';  CHECK (is_essential IN (0,1)) works the same
--   GLOB date check is dropped (a DATE column cannot hold a bad date)
--   strftime('%Y-%m',d) -> TO_CHAR(d,'YYYY-MM');  COALESCE or NVL;  PRAGMA foreign_keys not needed (always enforced)
--   DROP TABLE IF EXISTS is not available before 23c: use  DROP TABLE x CASCADE CONSTRAINTS;
--   Load CSVs with SQL*Loader or SQL Developer "Import Data" wizard.

CREATE TABLE budget_alert (
    alert_id      NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    budget_month  CHAR(7)      NOT NULL,
    category_id   NUMBER(10)   NOT NULL,
    budget_amount NUMBER(12,2),
    actual_spend  NUMBER(12,2),
    overspend     NUMBER(12,2),
    alert_time    TIMESTAMP DEFAULT SYSTIMESTAMP,
    CONSTRAINT uq_budget_alert UNIQUE (budget_month, category_id)
);

-- Procedure: flag every category whose net spend exceeds budget (one month, or all months if NULL)
CREATE OR REPLACE PROCEDURE sp_check_budget_breach (
    p_month  IN VARCHAR2 DEFAULT NULL,
    p_commit IN BOOLEAN  DEFAULT TRUE      -- FALSE when called from a trigger (no COMMIT allowed there)
) AS
BEGIN
    FOR r IN (
        SELECT b.category_id, b.budget_month, b.budget_amount,
               NVL(SUM(f.net_amount), 0) AS actual
        FROM   dim_budget b
        LEFT   JOIN fact_transactions f
               ON f.category_id = b.category_id
              AND TO_CHAR(f.txn_date, 'YYYY-MM') = b.budget_month
        WHERE  (p_month IS NULL OR b.budget_month = p_month)
        GROUP  BY b.category_id, b.budget_month, b.budget_amount
        HAVING NVL(SUM(f.net_amount), 0) > b.budget_amount
    ) LOOP
        MERGE INTO budget_alert a
        USING (SELECT r.budget_month AS m, r.category_id AS c FROM dual) s
        ON (a.budget_month = s.m AND a.category_id = s.c)
        WHEN MATCHED THEN UPDATE SET a.actual_spend = r.actual,
             a.overspend = r.actual - r.budget_amount, a.alert_time = SYSTIMESTAMP
        WHEN NOT MATCHED THEN INSERT (budget_month, category_id, budget_amount, actual_spend, overspend)
             VALUES (r.budget_month, r.category_id, r.budget_amount, r.actual, r.actual - r.budget_amount);
        DBMS_OUTPUT.PUT_LINE('BREACH ' || r.budget_month || ' category ' || r.category_id ||
                             ' over by ' || TO_CHAR(r.actual - r.budget_amount, 'FM99999990.00'));
    END LOOP;
    IF p_commit THEN COMMIT; END IF;
END sp_check_budget_breach;
/

-- Compound trigger: collects the months touched by an INSERT, then checks them after the statement.
-- (A plain row-level trigger that queries fact_transactions would raise ORA-04091 "table is mutating".)
CREATE OR REPLACE TRIGGER trg_fact_budget_check
FOR INSERT ON fact_transactions
COMPOUND TRIGGER
    TYPE t_months IS TABLE OF VARCHAR2(7) INDEX BY VARCHAR2(7);
    g_months t_months;

    AFTER EACH ROW IS
    BEGIN
        g_months(TO_CHAR(:NEW.txn_date, 'YYYY-MM')) := TO_CHAR(:NEW.txn_date, 'YYYY-MM');
    END AFTER EACH ROW;

    AFTER STATEMENT IS
        v_key VARCHAR2(7);
    BEGIN
        v_key := g_months.FIRST;
        WHILE v_key IS NOT NULL LOOP
            sp_check_budget_breach(v_key, FALSE);
            v_key := g_months.NEXT(v_key);
        END LOOP;
    END AFTER STATEMENT;
END trg_fact_budget_check;
/

-- Usage:  SET SERVEROUTPUT ON;  EXEC sp_check_budget_breach('2025-10');  SELECT * FROM budget_alert;

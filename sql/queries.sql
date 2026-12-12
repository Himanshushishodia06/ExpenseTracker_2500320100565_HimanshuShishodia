-- queries.sql : 7 queries answering the business questions (SQLite syntax).
-- Each query starts with a marker line "-- QUERY: <name>" that src/run_sql.py uses to split the file.
-- Lines starting with "ORACLE:" in comments show the Oracle SQL difference.

-- QUERY: q1_monthly_spend_trend
-- BQ1: How does spending change month to month? (LAG gives previous month for % change)
-- ORACLE: strftime('%Y-%m', d) -> TO_CHAR(d,'YYYY-MM'); LAG() syntax is identical.
WITH monthly AS (
    SELECT strftime('%Y-%m', txn_date) AS month,
           ROUND(SUM(net_amount), 2)   AS net_spend,
           COUNT(*)                    AS txn_count
    FROM   fact_transactions
    GROUP  BY strftime('%Y-%m', txn_date)
)
SELECT month, net_spend, txn_count,
       LAG(net_spend) OVER (ORDER BY month) AS prev_month_spend,
       ROUND(100.0 * (net_spend - LAG(net_spend) OVER (ORDER BY month))
             / LAG(net_spend) OVER (ORDER BY month), 2) AS mom_pct_change
FROM   monthly
ORDER  BY month;

-- QUERY: q2_category_spend
-- BQ2: Which categories take the biggest share of money? (window SUM for % of total)
SELECT c.category_name, c.category_group,
       ROUND(SUM(CASE WHEN f.txn_type = 'Expense' THEN f.amount ELSE 0 END), 2) AS gross_spend,
       ROUND(SUM(CASE WHEN f.txn_type = 'Refund'  THEN f.amount ELSE 0 END), 2) AS refunds,
       ROUND(SUM(f.net_amount), 2) AS net_spend,
       ROUND(100.0 * SUM(f.net_amount) / SUM(SUM(f.net_amount)) OVER (), 2) AS pct_of_total
FROM   fact_transactions f
JOIN   dim_category c ON c.category_id = f.category_id
GROUP  BY c.category_name, c.category_group
ORDER  BY net_spend DESC;

-- QUERY: q3_budget_vs_actual
-- BQ3: In which month/category did actual spend breach budget?
-- ORACLE: identical, except the view's strftime (see schema.sql). Use NVL(x,0) instead of COALESCE if you prefer.
SELECT b.budget_month, c.category_name, b.budget_amount,
       COALESCE(v.net_spend, 0) AS actual_spend,
       ROUND(COALESCE(v.net_spend, 0) - b.budget_amount, 2) AS variance,
       ROUND(100.0 * COALESCE(v.net_spend, 0) / b.budget_amount, 1) AS pct_used,
       CASE WHEN COALESCE(v.net_spend, 0) > b.budget_amount        THEN 'BREACH'
            WHEN COALESCE(v.net_spend, 0) >= 0.9 * b.budget_amount THEN 'WARNING'
            ELSE 'OK' END AS status
FROM   dim_budget b
JOIN   dim_category c ON c.category_id = b.category_id
LEFT   JOIN vw_monthly_category_spend v
       ON v.category_id = b.category_id AND v.month = b.budget_month
ORDER  BY b.budget_month, c.category_name;

-- QUERY: q4_payment_mode_distribution
-- BQ4: How is money spread across payment modes?
SELECT p.mode_name, p.mode_type,
       COUNT(*)                    AS txn_count,
       ROUND(SUM(f.net_amount), 2) AS net_spend,
       ROUND(AVG(f.amount), 2)     AS avg_txn_value,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2)           AS pct_of_txns,
       ROUND(100.0 * SUM(f.net_amount) / SUM(SUM(f.net_amount)) OVER (), 2) AS pct_of_spend
FROM   fact_transactions f
JOIN   dim_payment_mode p ON p.payment_mode_id = f.payment_mode_id
GROUP  BY p.mode_name, p.mode_type
ORDER  BY net_spend DESC;

-- QUERY: q5_refund_impact
-- BQ5a: How much do refunds reduce monthly spend?
SELECT strftime('%Y-%m', txn_date) AS month,
       ROUND(SUM(CASE WHEN txn_type = 'Expense' THEN amount ELSE 0 END), 2) AS gross_spend,
       ROUND(SUM(CASE WHEN txn_type = 'Refund'  THEN amount ELSE 0 END), 2) AS refund_amount,
       SUM(CASE WHEN txn_type = 'Refund' THEN 1 ELSE 0 END)                 AS refund_count,
       ROUND(100.0 * SUM(CASE WHEN txn_type = 'Refund' THEN amount ELSE 0 END)
             / SUM(CASE WHEN txn_type = 'Expense' THEN amount ELSE 0 END), 2) AS refund_pct_of_gross
FROM   fact_transactions
GROUP  BY strftime('%Y-%m', txn_date)
ORDER  BY month;

-- QUERY: q6_anomalies
-- BQ5b: Which expenses are unusually large? Rule: amount > 3 x the category's average expense.
-- ORACLE: replace ROUND(...,1) usage as-is; JOIN ... ON syntax is identical.
WITH cat_avg AS (
    SELECT category_id, AVG(amount) AS avg_amt
    FROM   fact_transactions
    WHERE  txn_type = 'Expense'
    GROUP  BY category_id
)
SELECT f.txn_id, f.txn_date, c.category_name, f.merchant, f.amount,
       ROUND(a.avg_amt, 2)          AS category_avg,
       ROUND(f.amount / a.avg_amt, 1) AS times_category_avg
FROM   fact_transactions f
JOIN   cat_avg a     ON a.category_id = f.category_id
JOIN   dim_category c ON c.category_id = f.category_id
WHERE  f.txn_type = 'Expense' AND f.amount > 3 * a.avg_amt
ORDER  BY times_category_avg DESC;

-- QUERY: q7_repeat_breach_categories
-- BQ3b: Which categories keep breaching, and in back-to-back months? (LAG on previous month's breach flag)
WITH m AS (
    SELECT b.category_id, b.budget_month,
           CASE WHEN COALESCE(v.net_spend, 0) > b.budget_amount THEN 1 ELSE 0 END AS breached,
           COALESCE(v.net_spend, 0) - b.budget_amount AS overspend
    FROM   dim_budget b
    LEFT   JOIN vw_monthly_category_spend v
           ON v.category_id = b.category_id AND v.month = b.budget_month
), flagged AS (
    SELECT m.*, LAG(breached) OVER (PARTITION BY category_id ORDER BY budget_month) AS prev_breached
    FROM m
)
SELECT c.category_name,
       SUM(breached) AS breach_months,
       SUM(CASE WHEN breached = 1 AND prev_breached = 1 THEN 1 ELSE 0 END) AS back_to_back_breaches,
       ROUND(SUM(CASE WHEN breached = 1 THEN overspend ELSE 0 END), 2)     AS total_overspend
FROM   flagged f
JOIN   dim_category c ON c.category_id = f.category_id
GROUP  BY c.category_name
ORDER  BY total_overspend DESC;

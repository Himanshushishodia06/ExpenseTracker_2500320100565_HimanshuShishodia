# Personal Expense Tracker and Budget Dashboard

Banking & Finance | Python + SQL (SQLite, with Oracle SQL / PL-SQL) + Excel + Power BI Desktop

**Author:** Himanshu Shishodia | **Roll No.:** 2500320100565 | **Branch/Section:** CSE / 23
**Email:** himanshushishodia2007@gmail.com | **GitHub:** https://github.com/Himanshushishodia06/ExpenseTracker_2500320100565_HimanshuShishodia | 

## 1. Overview
People rarely know where their money goes or when they overspend. This project generates a year of
synthetic personal transactions with deliberate data-quality problems, cleans them with a logged
pipeline, stores them in a star schema, answers five business questions with SQL and Python, and
presents the results in a 3-page Power BI dashboard (with an Excel route and an Oracle PL/SQL
budget-breach check).

## 2. Key Results
| KPI | Value |
|---|---|
| Transactions (clean) | 2,702 |
| Gross spend | INR 2,223,439.86 |
| Total refunds | INR 65,410.94 (2.94% of gross) |
| Net spend | INR 2,158,028.92 |
| Average monthly net spend | INR 179,835.74 |
| Peak month | 2025-10 (INR 225,330.79) |
| Lowest month | 2025-09 (INR 148,771.29) |
| Average expense value | INR 857.48 |
| Top category | Shopping (18.72% of net spend) |
| Top payment mode | UPI (39.96% of net spend) |
| Budget breaches | 25 of 120 category-months (20.83%) |
| Total overspend | INR 145,992.33 (worst category: Shopping) |
| Anomalies (> 3x category average) | 22 expenses, INR 98,150.50 |

## 3. Data Quality Summary
| Issue | Rule applied | Rows affected |
|---|---|---|
| Raw rows loaded | n/a | 2,732 |
| Duplicate transaction IDs | keep first, drop later copies | 30 |
| Text casing / whitespace | trim, collapse spaces, canonical spelling | 286 |
| Invalid dates | impute from previous ID, flag `date_imputed` | 22 |
| Negative amounts | store positive amount, sign in `net_amount` | 109 |
| Negative but typed Expense | reclassify as Refund (part of the 109) | 15 |
| Missing category, inferred | merchant-to-category map | 50 |
| Missing category, uncategorised | category 99 "Uncategorised" | 20 |
| Category names fixed | strip + Title Case | 3 |
| Category rows added | "Uncategorised" (ID 99) | 1 |
| Payment mode names fixed | canonical names | 2 |
| **Clean rows written** | 2,732 − 30 duplicates | **2,702** |

## 4. Project Structure
```
expense_tracker/
├── data/
│   ├── raw/                 # generated raw CSVs (with problems)
│   ├── clean/               # cleaned CSVs
│   └── expense.db           # SQLite database
├── src/
│   ├── generate_data.py
│   ├── clean_data.py
│   ├── run_sql.py
│   └── analyze.py
├── sql/
│   ├── schema.sql
│   ├── queries.sql
│   └── oracle_budget_check.sql
├── notebooks/expense_analysis.ipynb
├── tests/test_pipeline.py
├── reports/
│   ├── data_quality_log.csv
│   ├── kpis.json
│   ├── test_results.csv
│   ├── charts/              # 4 PNG charts
│   └── sql_outputs/         # one CSV per SQL query
├── powerbi/expense_dashboard.pbix
├── excel/expense_tracker.xlsx
├── requirements.txt
└── README.md
```

## 5. How to Run (5 steps)
Prerequisites: Python 3.9+, then `pip install -r requirements.txt`. Run everything from the project root.
```
1. python src/generate_data.py      # create raw CSVs (seed=42)
2. python src/clean_data.py         # clean + write data_quality_log.csv
3. python src/run_sql.py            # build SQLite DB, run 7 queries
4. python src/analyze.py            # kpis.json + 4 charts
5. python tests/test_pipeline.py    # 18 checks -> test_results.csv
```
Then open `notebooks/expense_analysis.ipynb` for the walkthrough, and the `.pbix` / `.xlsx` files for the dashboards.

## 6. Star Schema
One fact table (`fact_transactions`) and three dimensions (`dim_category`, `dim_payment_mode`,
`dim_budget`), with primary keys, foreign keys and CHECK constraints. ER diagram: [docs/er_diagram.png]

## 7. Tests
18 of 18 pipeline tests pass: duplicate keys, missing fields, value ranges, Python-vs-SQL parity,
foreign keys and no silent row loss. Results: `reports/test_results.csv`.

## 8. Limitations
- Data is synthetic for one person and one year (2025); it does not reflect real spending behaviour.
- Budgets are flat per category per month, so seasonal categories such as Shopping breach more often.
- 22 invalid dates were imputed from the previous transaction ID, so month totals carry small uncertainty.
- 20 rows remain "Uncategorised" because their merchant could not be matched.
- The anomaly rule (more than 3x the category average) is simple and ignores seasonality.
- The Oracle PL/SQL procedure and trigger are provided but depend on the Oracle environment used to test them.


## 9. Power BI Dashboard

### Executive Overview
![Executive Overview](docs/dashboard_p1_overview.png)

### Category & Budget Deep Dive
![Category & Budget Deep Dive](docs/dashboard_p2_budget.png)

### Payment & Trend Analysis
![Payment & Trend Analysis](docs/dashboard_p3_trends.png)

> Full 3-page PDF report: [expense_dashboard.pdf](reports/expense_dashboard.pdf)

## 10. Author
Himanshu Shishodia , 2500320100565 , ABESEC / CSE
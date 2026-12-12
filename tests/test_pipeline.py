"""test_pipeline.py - data/pipeline checks. Prints PASS/FAIL and saves reports/test_results.csv.
Run from project root AFTER clean_data.py, run_sql.py, analyze.py:  python tests/test_pipeline.py
"""
import json, sqlite3
from pathlib import Path
import pandas as pd

CLEAN, REPORTS = Path("data/clean"), Path("reports")
fact = pd.read_csv(CLEAN / "fact_transactions.csv")
cat = pd.read_csv(CLEAN / "dim_category.csv")
pm = pd.read_csv(CLEAN / "dim_payment_mode.csv")
bud = pd.read_csv(CLEAN / "dim_budget.csv")
con = sqlite3.connect("data/expense.db")
results = []

def check(name, ok, detail=""):
    results.append({"test": name, "status": "PASS" if ok else "FAIL", "detail": detail})
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")

# 1. duplicate keys
check("no_duplicate_txn_id", fact["txn_id"].is_unique, f"dups={fact['txn_id'].duplicated().sum()}")
check("no_duplicate_budget_keys", not bud.duplicated(["category_id", "budget_month"]).any())
# 2. missing required fields
req = ["txn_id", "txn_date", "category_id", "payment_mode_id", "merchant", "txn_type", "amount", "net_amount"]
check("no_nulls_in_required_fields", fact[req].isna().sum().sum() == 0, f"nulls={fact[req].isna().sum().sum()}")
# 3. valid value ranges
check("amount_positive", (fact["amount"] > 0).all())
check("txn_type_valid", fact["txn_type"].isin(["Expense", "Refund"]).all())
sign_ok = ((fact.txn_type == "Expense") & (fact.net_amount == fact.amount)) | ((fact.txn_type == "Refund") & (fact.net_amount == -fact.amount))
check("net_amount_sign_matches_type", sign_ok.all())
d = pd.to_datetime(fact["txn_date"], errors="coerce")
check("dates_valid_and_in_2025", d.notna().all() and d.between("2025-01-01", "2025-12-31").all())
check("row_count_at_least_2500", len(fact) >= 2500, f"rows={len(fact)}")
# 4. Python vs SQL total parity
py_total = round(fact["net_amount"].sum(), 2)
sql_total = round(con.execute("SELECT SUM(net_amount) FROM fact_transactions").fetchone()[0], 2)
check("python_vs_sql_total_net_spend", abs(py_total - sql_total) < 0.01, f"python={py_total} sql={sql_total}")
py_m = fact.assign(m=d.dt.strftime("%Y-%m")).groupby("m")["net_amount"].sum().round(2)
sql_m = pd.read_sql_query("SELECT strftime('%Y-%m',txn_date) m, ROUND(SUM(net_amount),2) s FROM fact_transactions GROUP BY m", con).set_index("m")["s"]
check("python_vs_sql_monthly_totals", (py_m - sql_m).abs().max() < 0.01, f"months={len(py_m)}")
kp = json.loads((REPORTS / "kpis.json").read_text())
check("kpis_json_matches_sql_total", abs(kp["net_spend"] - sql_total) < 0.01, f"kpi={kp['net_spend']}")
# 5. referential integrity
check("fact_category_fk", fact["category_id"].isin(cat["category_id"]).all())
check("fact_payment_mode_fk", fact["payment_mode_id"].isin(pm["payment_mode_id"]).all())
check("budget_category_fk", bud["category_id"].isin(cat["category_id"]).all())
check("sqlite_foreign_key_check_empty", len(con.execute("PRAGMA foreign_key_check").fetchall()) == 0)
# 6. no silent row loss (raw rows - logged duplicates = clean rows)
log = pd.read_csv(REPORTS / "data_quality_log.csv").set_index("issue")["rows_affected"]
check("no_silent_row_loss", log["raw_rows_loaded"] - log["duplicate_txn_id"] == len(fact),
      f"raw={log['raw_rows_loaded']} dups={log['duplicate_txn_id']} clean={len(fact)}")
# 7. budget coverage and month-end boundary rows present
check("budget_covers_all_category_months", len(bud) == 120)
check("month_end_dates_present", d.dt.is_month_end.sum() > 0, f"month_end_rows={d.dt.is_month_end.sum()}")

pd.DataFrame(results).to_csv(REPORTS / "test_results.csv", index=False)
fails = sum(r["status"] == "FAIL" for r in results)
print(f"\n{len(results) - fails}/{len(results)} passed")
raise SystemExit(1 if fails else 0)

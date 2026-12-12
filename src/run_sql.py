"""run_sql.py - builds SQLite DB, loads data/clean/, runs sql/queries.sql, exports each result to CSV.
Run from project root:  python src/run_sql.py
"""
import re, sqlite3
from pathlib import Path
import pandas as pd

DB, CLEAN, OUTDIR = Path("data/expense.db"), Path("data/clean"), Path("reports/sql_outputs")
OUTDIR.mkdir(parents=True, exist_ok=True)
if DB.exists():
    DB.unlink()                                   # rebuild from scratch so runs are repeatable

con = sqlite3.connect(DB)
con.execute("PRAGMA foreign_keys = ON")
con.executescript(Path("sql/schema.sql").read_text())          # 1. create tables, constraints, view

# 2. load: parents first so foreign keys are satisfied
for table in ["dim_category", "dim_payment_mode", "dim_budget", "fact_transactions"]:
    df = pd.read_csv(CLEAN / f"{table}.csv")
    df.to_sql(table, con, if_exists="append", index=False)     # append keeps our CHECK/PK/FK definitions
    print(f"loaded {table:18s} {len(df):5d} rows")
con.commit()

# 3. run each "-- QUERY: name" block and export to CSV
text = Path("sql/queries.sql").read_text()
parts = re.split(r"^-- QUERY:\s*(\w+)\s*$", text, flags=re.M)   # [pre, name1, body1, name2, body2, ...]
for name, body in zip(parts[1::2], parts[2::2]):
    result = pd.read_sql_query(body, con)
    result.to_csv(OUTDIR / f"{name}.csv", index=False)
    print(f"{name:32s} -> {len(result):4d} rows")
con.close()

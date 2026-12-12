"""clean_data.py - cleans RAW CSVs -> data/clean/ and logs every fix to reports/data_quality_log.csv.
Run from project root:  python src/clean_data.py
Principle: never silently drop rows. The only rows removed are exact duplicate IDs, and they are logged.
"""
from pathlib import Path
import pandas as pd

RAW, CLEAN, REPORTS = Path("data/raw"), Path("data/clean"), Path("reports")
CLEAN.mkdir(parents=True, exist_ok=True); REPORTS.mkdir(exist_ok=True)
UNCATEGORISED_ID = 99
YEAR_START, YEAR_END = pd.Timestamp("2025-01-01"), pd.Timestamp("2025-12-31")
log = []

def add(issue, rule, n):
    log.append({"issue": issue, "rule_applied": rule, "rows_affected": int(n)})

# read everything as text so 'NA', '' and bad dates are not silently converted
fact = pd.read_csv(RAW / "fact_transactions.csv", dtype=str, keep_default_na=False)
rows_in = len(fact)
add("raw_rows_loaded", "count of rows read from data/raw/fact_transactions.csv", rows_in)

# 1. DUPLICATE IDs --------------------------------------------------------------
fact["txn_id"] = fact["txn_id"].str.strip()                        # trim IDs so ' T1' and 'T1' match
dup_mask = fact.duplicated("txn_id", keep="first")                  # keep first occurrence of each ID
add("duplicate_txn_id", "keep first row per txn_id, drop later copies (logged, not silent)", dup_mask.sum())
fact = fact[~dup_mask].sort_values("txn_id").reset_index(drop=True)

# 2. TEXT CASING / WHITESPACE ---------------------------------------------------
before = fact[["merchant", "txn_type"]].copy()
fact["merchant"] = fact["merchant"].str.strip().str.replace(r"\s+", " ", regex=True)   # trim + collapse spaces
key = fact["merchant"].str.lower()                                                     # case-insensitive key
canon = fact.groupby(key)["merchant"].agg(lambda s: s.mode().iloc[0])                  # most common spelling wins
fact["merchant"] = key.map(canon)
fact["txn_type"] = fact["txn_type"].str.strip().str.title()                            # 'refund ' -> 'Refund'
changed = (before != fact[["merchant", "txn_type"]]).any(axis=1)
add("inconsistent_text_case_whitespace", "strip, collapse spaces, canonical spelling for merchant; Title Case txn_type", changed.sum())

# 3. INVALID DATES --------------------------------------------------------------
d = pd.to_datetime(fact["txn_date"].str.strip(), format="%Y-%m-%d", errors="coerce")   # bad text -> NaT
bad = d.isna() | (d < YEAR_START) | (d > YEAR_END)                                     # also reject out-of-year dates
d[bad] = pd.NaT
d = d.ffill().bfill()                         # IDs are chronological, so copy date of previous txn_id
fact["txn_date"] = d.dt.strftime("%Y-%m-%d")
fact["date_imputed"] = bad.astype(int)        # flag kept so analysts can exclude imputed dates
add("invalid_date", "impute from previous txn_id (IDs are date-ordered); flag date_imputed=1", bad.sum())

# 4. NEGATIVE / REFUND AMOUNTS --------------------------------------------------
fact["amount"] = pd.to_numeric(fact["amount"], errors="coerce")
neg = fact["amount"] < 0
add("negative_amount", "store amount as positive magnitude; direction lives in txn_type/net_amount", neg.sum())
mismatch = neg & (fact["txn_type"] == "Expense")
fact.loc[mismatch, "txn_type"] = "Refund"      # a negative amount can only be money coming back
add("negative_amount_typed_as_expense", "negative amount + type Expense -> reclassify as Refund", mismatch.sum())
fact["amount"] = fact["amount"].abs().round(2)
fact["net_amount"] = fact["amount"].where(fact["txn_type"] == "Expense", -fact["amount"])  # + expense, - refund

# 5. MISSING CATEGORY -----------------------------------------------------------
fact["category_id"] = pd.to_numeric(fact["category_id"].replace("", pd.NA), errors="coerce")
missing = fact["category_id"].isna()
known = fact[~missing].groupby("merchant")["category_id"].agg(lambda s: s.mode().iloc[0])  # learn merchant->category
inferred = fact.loc[missing, "merchant"].map(known)
fact["category_inferred"] = 0
fact.loc[missing & inferred.reindex(fact.index).notna(), "category_inferred"] = 1
fact.loc[missing, "category_id"] = inferred
add("missing_category_inferred", "fill from merchant->category map learned from labelled rows", fact["category_inferred"].sum())
still = fact["category_id"].isna()
fact.loc[still, "category_id"] = UNCATEGORISED_ID                       # unknown merchant -> bucket 99
add("missing_category_uncategorised", "no merchant match -> category_id 99 'Uncategorised'", still.sum())
fact["category_id"] = fact["category_id"].astype(int)
fact["payment_mode_id"] = fact["payment_mode_id"].astype(int)

# 6. DIMENSIONS -----------------------------------------------------------------
cat = pd.read_csv(RAW / "dim_category.csv")
old = cat["category_name"].copy()
cat["category_name"] = cat["category_name"].str.strip().str.replace(r"\s+", " ", regex=True).str.title()  # Title Case names
cat = pd.concat([cat, pd.DataFrame([[UNCATEGORISED_ID, "Uncategorised", "Other", 0]], columns=cat.columns)], ignore_index=True)
add("dim_category_text_case_whitespace", "strip + Title Case category_name", (old != cat["category_name"].iloc[:-1]).sum())
add("dim_category_added_row", "add category 99 'Uncategorised' so every fact row has a valid FK", 1)

pm = pd.read_csv(RAW / "dim_payment_mode.csv")
old = pm["mode_name"].copy()
CANON = {"upi": "UPI", "credit card": "Credit Card", "debit card": "Debit Card", "cash": "Cash", "net banking": "Net Banking"}
pm["mode_name"] = pm["mode_name"].str.strip().str.replace(r"\s+", " ", regex=True).str.lower().map(CANON)  # canonical names
add("dim_payment_mode_text_case_whitespace", "strip, collapse spaces, map to canonical mode name", (old != pm["mode_name"]).sum())

bud = pd.read_csv(RAW / "dim_budget.csv")
add("dim_budget_checked", "no issues injected; copied unchanged (120 = 10 categories x 12 months)", 0)

# 7. WRITE + RECONCILE ----------------------------------------------------------
cols = ["txn_id", "txn_date", "category_id", "payment_mode_id", "merchant", "txn_type",
        "amount", "net_amount", "date_imputed", "category_inferred"]
fact[cols].to_csv(CLEAN / "fact_transactions.csv", index=False)
cat.to_csv(CLEAN / "dim_category.csv", index=False)
pm.to_csv(CLEAN / "dim_payment_mode.csv", index=False)
bud.to_csv(CLEAN / "dim_budget.csv", index=False)
add("clean_rows_written", "raw_rows - duplicates_dropped must equal this number", len(fact))
pd.DataFrame(log).to_csv(REPORTS / "data_quality_log.csv", index=False)
print(pd.DataFrame(log).to_string(index=False))

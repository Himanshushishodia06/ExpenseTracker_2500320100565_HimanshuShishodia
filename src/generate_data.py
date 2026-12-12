"""generate_data.py - builds synthetic RAW CSVs (with deliberate data-quality problems).
Run from project root:  python src/generate_data.py
Output: data/raw/{fact_transactions,dim_category,dim_payment_mode,dim_budget}.csv
All amounts are in INR. YEAR 2025 (12 months). Fixed seed => same data every run.
"""
import calendar
from pathlib import Path
import numpy as np
import pandas as pd

SEED = 42
rng = np.random.default_rng(SEED)          # ASSUMPTION: one seeded generator -> reproducible
OUT = Path("data/raw")
OUT.mkdir(parents=True, exist_ok=True)
YEAR = 2025

# ---------------- dimension definitions ----------------
CATEGORIES = [  # id, name, group, is_essential
    (1, "Groceries", "Living", 1), (2, "Rent", "Housing", 1), (3, "Utilities", "Housing", 1),
    (4, "Transport", "Living", 1), (5, "Dining Out", "Lifestyle", 0), (6, "Entertainment", "Lifestyle", 0),
    (7, "Shopping", "Lifestyle", 0), (8, "Healthcare", "Living", 1), (9, "Education", "Growth", 0),
    (10, "Travel", "Lifestyle", 0)]
PAYMENT_MODES = [(1, "UPI", "Digital"), (2, "Debit Card", "Card"), (3, "Credit Card", "Card"),
                 (4, "Cash", "Cash"), (5, "Net Banking", "Digital")]

# category_id: (n_txns, mean_amount_INR, merchants, {month: seasonal boost})
PROFILE = {
    1: (620, 650, ["BigBasket", "DMart", "Blinkit", "Local Kirana"], {}),
    3: (190, 900, ["Electricity Board", "Airtel Broadband", "Jio Recharge", "Gas Agency"], {5: 1.3, 6: 1.3}),
    4: (520, 220, ["Uber", "Ola", "Metro Card Recharge", "Indian Oil Petrol"], {}),
    5: (470, 480, ["Swiggy", "Zomato", "Cafe Coffee Day", "Dominos"], {12: 1.3}),
    6: (250, 500, ["Netflix", "BookMyShow", "Spotify", "Steam"], {12: 1.4, 1: 1.2}),
    7: (300, 1400, ["Amazon", "Flipkart", "Myntra", "Decathlon"], {10: 1.8, 11: 1.8, 3: 1.2}),
    8: (150, 800, ["Apollo Pharmacy", "1mg", "City Clinic"], {7: 1.3, 8: 1.3}),
    9: (90, 1800, ["Udemy", "Coursera", "College Bookstore"], {1: 2.0, 7: 2.0, 8: 1.5}),
    10: (100, 3500, ["IRCTC", "MakeMyTrip", "RedBus", "IndiGo"], {5: 2.0, 6: 1.8, 12: 2.2}),
}
MODE_W = {"default": [.45, .15, .20, .12, .08], 2: [0, 0, 0, 0, 1], 3: [.50, .05, .15, 0, .30],
          10: [.20, .05, .50, 0, .25]}       # payment-mode probabilities per category
RENT_AMOUNT = 14000

# ---------------- clean-ish base facts ----------------
rows = []
for cid, (n, mu, merchants, boost) in PROFILE.items():
    w = np.array([boost.get(m, 1.0) for m in range(1, 13)], float)
    months = rng.choice(np.arange(1, 13), size=n, p=w / w.sum())
    s = 0.45                                                     # log-normal spread
    amts = rng.lognormal(np.log(mu) - 0.5 * s ** 2, s, n).round(2).clip(min=20)
    pw = MODE_W.get(cid, MODE_W["default"])
    modes = rng.choice([1, 2, 3, 4, 5], size=n, p=pw)
    for m, a, pm in zip(months, amts, modes):
        day = int(rng.integers(1, calendar.monthrange(YEAR, int(m))[1] + 1))
        rows.append([f"{YEAR}-{m:02d}-{day:02d}", cid, int(pm), str(rng.choice(merchants)), "Expense", float(a)])
for m in range(1, 13):                                            # fixed monthly rent
    rows.append([f"{YEAR}-{m:02d}-{int(rng.integers(1, 6)):02d}", 2, 5, "Landlord Transfer", "Expense", float(RENT_AMOUNT)])
df = pd.DataFrame(rows, columns=["txn_date", "category_id", "payment_mode_id", "merchant", "txn_type", "amount"])

# month-boundary test cases: force 3 txns on the 1st and 3 on the last day of every month
non_rent = df.index[df.category_id != 2].to_numpy()
for m in range(1, 13):
    pick = rng.choice(non_rent, 6, replace=False)
    df.loc[pick[:3], "txn_date"] = f"{YEAR}-{m:02d}-01"
    df.loc[pick[3:], "txn_date"] = f"{YEAR}-{m:02d}-{calendar.monthrange(YEAR, m)[1]:02d}"

# anomalies (legit but unusual): 10 big-ticket expenses, 6-12x normal
anom = rng.choice(non_rent, 10, replace=False)
df.loc[anom, "amount"] = (df.loc[anom, "amount"] * rng.uniform(6, 12, 10)).round(2)

df = df.sort_values("txn_date", kind="mergesort").reset_index(drop=True)
df.insert(0, "txn_id", [f"T{i:05d}" for i in range(1, len(df) + 1)])

# ---------------- inject data-quality issues ----------------
non_rent = df.index[df.category_id != 2].to_numpy()
# (a) refunds: ~3.5% of rows, stored as NEGATIVE amounts with txn_type Refund
ref = rng.choice(non_rent, int(0.035 * len(df)), replace=False)
df.loc[ref, "txn_type"] = "Refund"
df.loc[ref, "amount"] = -(df.loc[ref, "amount"] * rng.uniform(0.3, 1.0, len(ref))).round(2)
# (b) sign/type mismatch: 15 rows are Expense but amount is negative
rest = np.setdiff1d(non_rent, ref)
mis = rng.choice(rest, 15, replace=False)
df.loc[mis, "amount"] = -df.loc[mis, "amount"]
df["category_id"] = df["category_id"].astype("Int64")
# (c) missing category: 70 rows; 20 of them also lose a recognisable merchant
rest = np.setdiff1d(non_rent, np.concatenate([ref, mis]))
miss = rng.choice(rest, 70, replace=False)
df.loc[miss, "category_id"] = pd.NA
df.loc[miss[:20], "merchant"] = "Misc Payment"
# (d) inconsistent casing / whitespace in text columns
def dirty(s):
    k = int(rng.integers(0, 4))
    return [s.upper(), s.lower(), "  " + s + " ", s.replace(" ", "  ")][k]
for col, frac in [("merchant", 0.08), ("txn_type", 0.06)]:
    idx = rng.choice(df.index, int(frac * len(df)), replace=False)
    df.loc[idx, col] = df.loc[idx, col].map(dirty)
# (e) invalid dates: 22 rows
bad_dates = ["2025-02-30", "2025-13-05", "31/04/2025", "NA", "", "2025-00-10", "32-01-2025"]
idx = rng.choice(df.index, 22, replace=False)
df["txn_date"] = df["txn_date"].astype(object)
for i, ix in enumerate(idx):
    df.at[ix, "txn_date"] = bad_dates[i % len(bad_dates)]
# (f) duplicate IDs: 30 exact duplicate rows appended
dups = df.sample(30, random_state=SEED)
df = pd.concat([df, dups]).sort_values("txn_id", kind="mergesort").reset_index(drop=True)

# ---------------- dimensions (raw, slightly dirty) ----------------
dim_cat = pd.DataFrame(CATEGORIES, columns=["category_id", "category_name", "category_group", "is_essential"])
dim_cat.loc[0, "category_name"] = "groceries "; dim_cat.loc[1, "category_name"] = "RENT"
dim_cat.loc[4, "category_name"] = " dining out"
dim_pm = pd.DataFrame(PAYMENT_MODES, columns=["payment_mode_id", "mode_name", "mode_type"])
dim_pm.loc[0, "mode_name"] = "upi"; dim_pm.loc[2, "mode_name"] = " Credit  card"
# budget: flat monthly budget per category = 1.10 x expected monthly spend (rounded to 100)
bud = []
for cid, name, *_ in CATEGORIES:
    expected = RENT_AMOUNT if cid == 2 else PROFILE[cid][0] * PROFILE[cid][1] / 12
    amt = max(100, round(expected * 1.10 / 100) * 100)
    for m in range(1, 13):
        bud.append([cid, f"{YEAR}-{m:02d}", float(amt)])
dim_bud = pd.DataFrame(bud, columns=["category_id", "budget_month", "budget_amount"])
dim_bud.insert(0, "budget_id", range(1, len(dim_bud) + 1))

df.to_csv(OUT / "fact_transactions.csv", index=False)
dim_cat.to_csv(OUT / "dim_category.csv", index=False)
dim_pm.to_csv(OUT / "dim_payment_mode.csv", index=False)
dim_bud.to_csv(OUT / "dim_budget.csv", index=False)
print(f"fact_transactions: {len(df)} rows | dim_category: {len(dim_cat)} | "
      f"dim_payment_mode: {len(dim_pm)} | dim_budget: {len(dim_bud)}")

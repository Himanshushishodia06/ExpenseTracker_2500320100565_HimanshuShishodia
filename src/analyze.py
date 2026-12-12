"""analyze.py - computes KPIs -> reports/kpis.json and saves 4 charts -> reports/charts/*.png
Run from project root:  python src/analyze.py   (needs: pandas, matplotlib)
"""
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")                      # no display needed
import matplotlib.pyplot as plt
import pandas as pd

CLEAN, REPORTS = Path("data/clean"), Path("reports")
CHARTS = REPORTS / "charts"; CHARTS.mkdir(parents=True, exist_ok=True)

f = pd.read_csv(CLEAN / "fact_transactions.csv", parse_dates=["txn_date"])
cat = pd.read_csv(CLEAN / "dim_category.csv")
pm = pd.read_csv(CLEAN / "dim_payment_mode.csv")
bud = pd.read_csv(CLEAN / "dim_budget.csv")
f = f.merge(cat, on="category_id").merge(pm, on="payment_mode_id")
f["month"] = f["txn_date"].dt.strftime("%Y-%m")

# ---------- KPI calculations ----------
monthly = f.groupby("month")["net_amount"].sum().round(2)
by_cat = f.groupby("category_name")["net_amount"].sum().sort_values(ascending=False)
by_pm = f.groupby("mode_name")["net_amount"].sum().sort_values(ascending=False)
gross = f.loc[f.txn_type == "Expense", "amount"].sum()
refunds = f.loc[f.txn_type == "Refund", "amount"].sum()

# budget vs actual (ASSUMPTION: breach = monthly net spend strictly greater than that month's budget)
act = f.groupby(["month", "category_id"])["net_amount"].sum().rename("actual").reset_index()
b = bud.merge(act, left_on=["budget_month", "category_id"], right_on=["month", "category_id"], how="left")
b["actual"] = b["actual"].fillna(0)
b["breach"] = b["actual"] > b["budget_amount"]
b["overspend"] = (b["actual"] - b["budget_amount"]).clip(lower=0)
b = b.merge(cat, on="category_id")

# anomalies (ASSUMPTION: expense > 3x average expense of its category - same rule as SQL q6)
exp = f[f.txn_type == "Expense"].copy()
exp["cat_avg"] = exp.groupby("category_id")["amount"].transform("mean")
anomalies = exp[exp["amount"] > 3 * exp["cat_avg"]]

kpis = {
    "total_transactions": int(len(f)),
    "gross_spend": round(float(gross), 2),
    "total_refunds": round(float(refunds), 2),
    "net_spend": round(float(f["net_amount"].sum()), 2),
    "refund_pct_of_gross": round(float(100 * refunds / gross), 2),
    "avg_monthly_net_spend": round(float(monthly.mean()), 2),
    "peak_month": monthly.idxmax(), "peak_month_spend": float(monthly.max()),
    "lowest_month": monthly.idxmin(), "lowest_month_spend": float(monthly.min()),
    "avg_expense_value": round(float(f.loc[f.txn_type == "Expense", "amount"].mean()), 2),
    "top_category": by_cat.index[0], "top_category_share_pct": round(float(100 * by_cat.iloc[0] / by_cat.sum()), 2),
    "top_payment_mode": by_pm.index[0], "top_payment_mode_share_pct": round(float(100 * by_pm.iloc[0] / by_pm.sum()), 2),
    "budget_cells": int(len(b)), "breach_cells": int(b["breach"].sum()),
    "breach_rate_pct": round(float(100 * b["breach"].mean()), 2),
    "total_overspend": round(float(b["overspend"].sum()), 2),
    "worst_breach_category": b.groupby("category_name")["overspend"].sum().idxmax(),
    "anomaly_count": int(len(anomalies)),
    "anomaly_amount": round(float(anomalies["amount"].sum()), 2),
    "imputed_dates": int(f["date_imputed"].sum()),
    "uncategorised_rows": int((f["category_id"] == 99).sum()),
}
(REPORTS / "kpis.json").write_text(json.dumps(kpis, indent=2))
print(json.dumps(kpis, indent=2))

# ---------- charts ----------
plt.rcParams.update({"figure.dpi": 120, "axes.grid": True, "grid.alpha": .3})

# Chart 1: monthly net spend trend
fig, ax = plt.subplots(figsize=(9, 4.5))
ax.plot(monthly.index, monthly.values, marker="o", color="#1f77b4")
ax.set_title("Monthly Net Spend (Expenses minus Refunds), 2025"); ax.set_xlabel("Month"); ax.set_ylabel("Net spend (INR)")
plt.xticks(rotation=45); fig.tight_layout(); fig.savefig(CHARTS / "1_monthly_trend.png"); plt.close(fig)

# Chart 2: payment mode share of spend and of transaction count
fig, axes = plt.subplots(1, 2, figsize=(11, 4.5))
axes[0].pie(by_pm.values, labels=by_pm.index, autopct="%1.1f%%", startangle=90)
axes[0].set_title("Share of Net Spend by Payment Mode")
cnt = f["mode_name"].value_counts()
axes[1].bar(cnt.index, cnt.values, color="#ff7f0e")
axes[1].set_title("Transaction Count by Payment Mode"); axes[1].set_xlabel("Payment mode"); axes[1].set_ylabel("Transactions")
plt.setp(axes[1].get_xticklabels(), rotation=30); fig.tight_layout(); fig.savefig(CHARTS / "2_payment_mode.png"); plt.close(fig)

# Chart 3: category net spend (horizontal bars, largest on top)
fig, ax = plt.subplots(figsize=(9, 5))
s = by_cat.sort_values()
ax.barh(s.index, s.values, color="#2ca02c")
ax.set_title("Net Spend by Category, 2025"); ax.set_xlabel("Net spend (INR)"); ax.set_ylabel("Category")
fig.tight_layout(); fig.savefig(CHARTS / "3_category_spend.png"); plt.close(fig)

# Chart 4: budget breach - months breached and total overspend per category (problem area)
br = b.groupby("category_name").agg(months=("breach", "sum"), overspend=("overspend", "sum")).sort_values("overspend")
fig, ax = plt.subplots(figsize=(9, 5))
bars = ax.barh(br.index, br["overspend"], color="#d62728")
for bar, m in zip(bars, br["months"]):
    ax.text(bar.get_width(), bar.get_y() + bar.get_height() / 2, f" {int(m)} mo", va="center")
ax.set_title("Budget Breaches: Total Overspend by Category (label = months breached)")
ax.set_xlabel("Total overspend (INR)"); ax.set_ylabel("Category")
fig.tight_layout(); fig.savefig(CHARTS / "4_budget_breach.png"); plt.close(fig)
print("saved 4 charts to", CHARTS)

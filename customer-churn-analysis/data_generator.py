"""Synthetic dataset generator (>= 5,000 customers) with realistic churn behaviour.

Produces two CSVs in ./data:
  customers.csv - one row per customer (the 11 required columns)
  activity.csv  - one row per (Customer_ID, Activity_Month) in which the customer had a valid
                  order/activity. Churned customers stop appearing; active customers may skip months,
                  so "active" is NOT assumed for every month.
Churn probability depends on contract, subscription, region, payment method, tenure (early-life spike)
and signup cohort, so the analysis has real patterns to find.
"""
from __future__ import annotations
from pathlib import Path
import numpy as np
import pandas as pd

DATA_DIR = Path(__file__).resolve().parent / "data"
N_MONTHS = 24                      # signups from Jan-2024 .. Dec-2025
OBS_END = "2025-12"                # last observed month
BASE_HAZARD, SKIP_PROB = 0.030, 0.07
SUBS = {"Basic": (0.45, 19.99, 29.99, 1.30), "Standard": (0.35, 44.99, 59.99, 1.00), "Premium": (0.20, 89.99, 109.99, 0.75)}
CONTRACT = {"Month-to-Month": (0.55, 1.9), "One Year": (0.25, 0.8), "Two Year": (0.20, 0.35)}
REGION = {"North": (0.22, 1.0), "South": (0.24, 1.35), "East": (0.20, 0.9), "West": (0.22, 0.95), "Central": (0.12, 1.1)}
PAY = {"Credit Card": (0.28, 1.0), "Debit Card": (0.20, 1.0), "Bank Transfer": (0.20, 0.85),
       "PayPal": (0.14, 1.0), "Electronic Check": (0.18, 1.4)}
EARLY = {1: 2.6, 2: 1.7, 3: 1.3}   # hazard multiplier by months since signup (weak onboarding)


def _pick(rng, table, n):
    keys = list(table)
    return rng.choice(keys, size=n, p=[table[k][0] for k in keys])


def generate_dataset(n: int = 6000, seed: int = 42, out_dir: Path = DATA_DIR, dirty: bool = True):
    """Generate customers + activity and write them to CSV. Returns (customers_df, activity_df)."""
    rng = np.random.default_rng(seed)
    w = np.linspace(1.0, 1.4, N_MONTHS); w /= w.sum()          # acquisition grows over time
    sm = rng.choice(N_MONTHS, size=n, p=w)
    sub, con, reg, pay = (_pick(rng, t, n) for t in (SUBS, CONTRACT, REGION, PAY))
    base = pd.Period("2024-01", "M")
    cust, act = [], []
    for i in range(n):
        m0, max_idx = int(sm[i]), N_MONTHS - 1 - int(sm[i])
        cohort_mult = 0.7 if 8 <= m0 <= 10 else (1.3 if 14 <= m0 <= 16 else 1.0)  # good / bad cohorts
        h = BASE_HAZARD * CONTRACT[con[i]][1] * SUBS[sub[i]][3] * REGION[reg[i]][1] * PAY[pay[i]][1] * cohort_mult
        active, churned = [0], False
        for k in range(1, max_idx + 1):
            if rng.random() < min(h * EARLY.get(k, 1.0), 0.6):
                churned = True
                break
            if rng.random() > SKIP_PROB:
                active.append(k)
        last = active[-1]
        s_day = int(rng.integers(1, 29))
        signup = (base + m0).to_timestamp() + pd.Timedelta(days=s_day - 1)
        l_day = int(rng.integers(s_day, 29)) if last == 0 else int(rng.integers(1, 29))
        last_dt = (base + m0 + last).to_timestamp() + pd.Timedelta(days=l_day - 1)
        lo, hi = SUBS[sub[i]][1], SUBS[sub[i]][2]
        charge = round(float(rng.uniform(lo, hi)), 2)
        tenure = (last if churned else max_idx) + 1
        cid = f"C{i + 1:05d}"
        cust.append((cid, signup.date(), last_dt.date(), sub[i], charge, round(charge * len(active), 2),
                     "Churned" if churned else "Active", pay[i], con[i], reg[i], tenure))
        act += [(cid, str(base + m0 + k)) for k in active]
    cols = ["Customer_ID", "Signup_Date", "Last_Activity_Date", "Subscription_Type", "Monthly_Charges", "Total_Revenue",
            "Customer_Status", "Payment_Method", "Contract_Type", "Region", "Tenure_Months"]
    customers = pd.DataFrame(cust, columns=cols)
    activity = pd.DataFrame(act, columns=["Customer_ID", "Activity_Month"])
    out = customers.copy()
    if dirty:   # inject a little realistic noise so the cleaning module has work to do
        out.loc[rng.choice(n, 12, replace=False), "Payment_Method"] = np.nan
        out = pd.concat([out, out.sample(25, random_state=seed)], ignore_index=True)
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    out.to_csv(Path(out_dir) / "customers.csv", index=False)
    activity.to_csv(Path(out_dir) / "activity.csv", index=False)
    return customers, activity


if __name__ == "__main__":
    c, a = generate_dataset()
    print(f"Generated {len(c)} customers and {len(a)} activity rows in {DATA_DIR}")

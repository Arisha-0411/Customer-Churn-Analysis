"""Revenue-loss analysis.

HISTORICAL revenue of churned customers = Total_Revenue already collected (past, not recoverable, not a 'loss').
ESTIMATED MRR LOST = sum of Monthly_Charges of churned customers (recurring revenue that would have continued
each month had they stayed). Each customer is counted once in each measure (no double counting).
"""
from __future__ import annotations
import pandas as pd
import sql_queries as sq

EXPLANATION = ("**Historical revenue** is money churned customers already paid before leaving - it is in the past and is "
               "not a loss. **Estimated MRR lost** is the monthly recurring revenue that disappeared when they left "
               "(sum of their Monthly_Charges); it is the forward-looking impact, and x12 gives an annualised estimate.")


def revenue_summary(k: dict) -> dict:
    base = k["mrr_lost"] + k["active_mrr"]          # MRR if nobody had churned
    tr = k["total_revenue"]
    return {"total_revenue": k["total_revenue"], "historical_churned_revenue": k["churned_historical_revenue"],
            "churned_share_of_revenue": round(k["churned_historical_revenue"] / tr * 100, 2) if tr else 0.0,
            "mrr_lost": k["mrr_lost"], "annualised_mrr_lost": k["annualised_mrr_lost"], "active_mrr": k["active_mrr"],
            "mrr_lost_pct": round(k["mrr_lost"] / base * 100, 2) if base else 0.0,
            "avg_churned_charge": k["avg_churned_charge"], "churned_customers": k["churned_customers"]}


def revenue_trend(conn, f) -> pd.DataFrame:
    return sq.run(conn, "revenue_trend", f)


def churn_mrr_trend(conn, f) -> pd.DataFrame:
    d = sq.run(conn, "churn_mrr_trend", f)
    d["cumulative_mrr_lost"] = d["mrr_lost"].cumsum().round(2)
    return d

"""Churn metrics. Thin layer over the SQL queries in sql_queries.py."""
from __future__ import annotations
import pandas as pd
import sql_queries as sq

_INT = ["total_customers", "active_customers", "churned_customers"]


def get_kpis(conn, f) -> dict:
    """Headline KPIs (computed by SQL; zeros if the filter selects nobody)."""
    k = sq.run(conn, "kpis", f).iloc[0].fillna(0).to_dict()
    for c in _INT:
        k[c] = int(k[c])
    k["annualised_mrr_lost"] = round(k["mrr_lost"] * 12, 2)
    return k


def monthly_churn(conn, f) -> pd.DataFrame:
    """Monthly churn rate (%) = churned in month / customers at risk at start of month."""
    d = sq.run(conn, "monthly_churn", f)
    d = d[d["customers_at_risk"] > 0].copy()
    d["churn_rate"] = (d["churned"] / d["customers_at_risk"] * 100).round(2)
    return d


def breakdown(conn, f, dim: str) -> pd.DataFrame:
    """dim in {subscription, region, contract, payment}."""
    return sq.run(conn, f"churn_by_{dim}", f)

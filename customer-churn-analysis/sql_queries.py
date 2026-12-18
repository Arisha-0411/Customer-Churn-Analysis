"""SQL layer. Every KPI / table in the dashboard is produced by a query defined here.

All queries start from a CTE `f` = customers that pass the sidebar filters (date range, subscription, region),
so every metric responds to filters. Values are passed as bound parameters (no string-built SQL values).
Churn month = the month AFTER the customer's last activity (the first month they were missing).
"""
from __future__ import annotations
import sqlite3
from typing import NamedTuple
import pandas as pd


class Filters(NamedTuple):
    start: str
    end: str
    subscriptions: tuple
    regions: tuple


CHURN_MONTH = "strftime('%Y-%m', Last_Activity_Date, 'start of month', '+1 month')"
IS_CH = "Customer_Status = 'Churned'"


def build_cte(f: Filters | None):
    """Return (WITH-clause, params) for the filtered customer set."""
    if f is None:
        return "WITH f AS (SELECT * FROM customers)", []
    where, params = ["date(Signup_Date) BETWEEN ? AND ?"], [f.start, f.end]
    for col, vals in (("Subscription_Type", f.subscriptions), ("Region", f.regions)):
        if vals:
            where.append(f"{col} IN ({','.join('?' * len(vals))})"); params += list(vals)
        else:
            where.append("1=0")           # nothing selected -> empty result
    return "WITH f AS (SELECT * FROM customers WHERE " + " AND ".join(where) + ")", params


def _by(col: str) -> str:
    """Churn / revenue breakdown by one dimension."""
    return f"""SELECT {col} AS Segment, COUNT(*) AS customers, SUM({IS_CH}) AS churned,
        ROUND(100.0*SUM({IS_CH})/COUNT(*),2) AS churn_rate,
        ROUND(SUM(CASE WHEN {IS_CH} THEN Monthly_Charges ELSE 0 END),2) AS mrr_lost,
        ROUND(SUM(CASE WHEN {IS_CH} THEN Total_Revenue ELSE 0 END),2) AS churned_revenue,
        ROUND(SUM(Total_Revenue),2) AS total_revenue
        FROM f GROUP BY {col} ORDER BY churn_rate DESC"""


QUERIES = {
    # 1-6, 8: headline KPIs (total, active, churned, churn rate, retention rate, avg lifetime, MRR lost)
    "kpis": f"""SELECT COUNT(*) AS total_customers,
        SUM(Customer_Status='Active') AS active_customers,
        SUM({IS_CH}) AS churned_customers,
        ROUND(100.0*SUM({IS_CH})/COUNT(*),2) AS churn_rate,
        ROUND(100.0*SUM(Customer_Status='Active')/COUNT(*),2) AS retention_rate,
        ROUND(AVG(Tenure_Months),2) AS avg_lifetime_months,
        ROUND(SUM(CASE WHEN {IS_CH} THEN Monthly_Charges ELSE 0 END),2) AS mrr_lost,
        ROUND(SUM(CASE WHEN Customer_Status='Active' THEN Monthly_Charges ELSE 0 END),2) AS active_mrr,
        ROUND(SUM(Total_Revenue),2) AS total_revenue,
        ROUND(SUM(CASE WHEN {IS_CH} THEN Total_Revenue ELSE 0 END),2) AS churned_historical_revenue,
        ROUND(AVG(CASE WHEN {IS_CH} THEN Monthly_Charges END),2) AS avg_churned_charge,
        ROUND(AVG(CASE WHEN Customer_Status='Active' THEN Monthly_Charges END),2) AS avg_active_charge
        FROM f""",
    # 7: monthly churn rate = customers lost in month / customers at risk at start of month
    "monthly_churn": f"""SELECT m.Month,
        (SELECT COUNT(*) FROM f WHERE strftime('%Y-%m',Signup_Date) < m.Month
            AND (Customer_Status='Active' OR {CHURN_MONTH} >= m.Month)) AS customers_at_risk,
        (SELECT COUNT(*) FROM f WHERE {IS_CH} AND {CHURN_MONTH} = m.Month) AS churned
        FROM (SELECT DISTINCT strftime('%Y-%m',Signup_Date) AS Month FROM f) m ORDER BY m.Month""",
    "churn_by_subscription": _by("Subscription_Type"),      # 9
    "churn_by_region": _by("Region"),                       # 10
    "churn_by_contract": _by("Contract_Type"),              # 11 (distribution = customers column)
    "churn_by_payment": _by("Payment_Method"),
    # 12: monthly acquisition
    "signup_trend": "SELECT strftime('%Y-%m',Signup_Date) AS Month, COUNT(*) AS new_customers FROM f GROUP BY 1 ORDER BY 1",
    # revenue billed per month (customers active that month x their monthly charge)
    "revenue_trend": """SELECT a.Activity_Month AS Month, ROUND(SUM(f.Monthly_Charges),2) AS revenue,
        COUNT(DISTINCT a.Customer_ID) AS active_customers
        FROM activity a JOIN f ON f.Customer_ID = a.Customer_ID GROUP BY a.Activity_Month ORDER BY 1""",
    # MRR that disappeared in each churn month
    "churn_mrr_trend": f"""SELECT {CHURN_MONTH} AS Month, COUNT(*) AS churned_customers,
        ROUND(SUM(Monthly_Charges),2) AS mrr_lost FROM f WHERE {IS_CH} GROUP BY 1 ORDER BY 1""",
    "customers": "SELECT * FROM f ORDER BY Customer_ID",
    "activity": "SELECT a.Customer_ID, a.Activity_Month FROM activity a JOIN f ON f.Customer_ID = a.Customer_ID",
}


def run(conn: sqlite3.Connection, name: str, f: Filters | None = None) -> pd.DataFrame:
    """Execute a named query under the given filters."""
    cte, params = build_cte(f)
    return pd.read_sql_query(f"{cte} {QUERIES[name]}", conn, params=params)

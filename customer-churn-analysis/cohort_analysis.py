"""Cohort analysis - the 6-step workflow.
Active customer rule: a customer is active in a month ONLY if they have an activity record in that month.
Months after the observation window are NaN (unobserved), never 0% retention.
"""
from __future__ import annotations
import numpy as np
import pandas as pd
import plotly.graph_objects as go


def identify_cohorts(customers: pd.DataFrame) -> pd.DataFrame:
    """STEP 1: unique customer -> first signup date -> Cohort_Month (month start)."""
    t = customers.drop_duplicates("Customer_ID")[["Customer_ID", "Signup_Date"]].copy()
    t["First_Order_Date"] = pd.to_datetime(t["Signup_Date"])
    t["Cohort_Month"] = t["First_Order_Date"].dt.to_period("M").dt.to_timestamp()
    return t[["Customer_ID", "First_Order_Date", "Cohort_Month"]].sort_values(["Cohort_Month", "Customer_ID"]).reset_index(drop=True)


def cohort_index_table(first: pd.DataFrame, activity: pd.DataFrame) -> pd.DataFrame:
    """STEP 2: Cohort_Index = (ActYear-CohortYear)*12 + (ActMonth-CohortMonth)."""
    a = activity.drop_duplicates(["Customer_ID", "Activity_Month"]).copy()
    a["Activity_Month"] = pd.to_datetime(a["Activity_Month"] + "-01")
    a = a.merge(first[["Customer_ID", "Cohort_Month"]], on="Customer_ID")
    a["Cohort_Index"] = ((a["Activity_Month"].dt.year - a["Cohort_Month"].dt.year) * 12
                         + (a["Activity_Month"].dt.month - a["Cohort_Month"].dt.month))
    a = a[a["Cohort_Index"] >= 0]
    return a[["Customer_ID", "Cohort_Month", "Activity_Month", "Cohort_Index"]].sort_values(["Cohort_Month", "Customer_ID", "Cohort_Index"]).reset_index(drop=True)


def cohort_counts(idx_tbl: pd.DataFrame, obs_end: str) -> pd.DataFrame:
    """STEP 3: unique active customers per (cohort, index). Unobserved future months are NaN."""
    if idx_tbl.empty:
        return pd.DataFrame()
    c = idx_tbl.groupby(["Cohort_Month", "Cohort_Index"])["Customer_ID"].nunique().unstack(fill_value=0)
    end = pd.Timestamp(obs_end)
    max_idx = np.array([(end.year - m.year) * 12 + (end.month - m.month) for m in c.index])
    c = c.reindex(columns=range(int(max_idx.max()) + 1), fill_value=0).astype(float)
    return c.mask(np.arange(c.shape[1])[None, :] > max_idx[:, None])


def retention_matrix(counts: pd.DataFrame) -> pd.DataFrame:
    """STEP 4: retention % = active in month k / active in month 0 * 100."""
    return (counts.div(counts[0], axis=0) * 100).round(2) if not counts.empty else counts


def dropoff_matrix(ret: pd.DataFrame) -> pd.DataFrame:
    """Drop-off (pts) = previous month retention - current month retention (negative = customers came back)."""
    return ret.shift(1, axis=1) - ret


def retention_insights(counts: pd.DataFrame, ret: pd.DataFrame) -> dict | None:
    """STEP 5: drop-off points, best/poor cohorts, retention trend."""
    if counts.empty or counts.shape[1] < 2:
        return None
    drop = dropoff_matrix(ret)
    avg = drop.iloc[:, 1:].mean().dropna()
    if avg.empty:
        return None
    w = int(avg.idxmax())
    ok = counts[w].notna()
    curve = pd.Series({k: counts.loc[counts[k].notna(), k].sum() / counts.loc[counts[k].notna(), 0].sum() * 100
                       for k in counts.columns})
    kmax = min(3, counts.shape[1] - 1)
    elig = counts.index[counts[kmax].notna()]
    score = ret.loc[elig, list(range(1, kmax + 1))].mean(axis=1).dropna()
    fmt = lambda s: s.rename(index=lambda d: d.strftime("%b %Y"))
    cell = drop.iloc[:, 1:].stack()
    return {"worst_idx": w, "worst_drop": float(avg[w]), "avg_drop": avg, "curve": curve, "kmax": kmax,
            "customers_lost": float((counts.loc[ok, w - 1] - counts.loc[ok, w]).sum()),
            "best": fmt(score.nlargest(3)), "poor": fmt(score.nsmallest(3)),
            "best_ts": score.idxmax() if len(score) else None,
            "top_cell": (cell.idxmax()[0].strftime("%b %Y"), int(cell.idxmax()[1]), float(cell.max())) if len(cell) else None}


def run_cohort_analysis(customers: pd.DataFrame, activity: pd.DataFrame, obs_end: str) -> dict:
    """Run steps 1-5 and return every intermediate table."""
    first = identify_cohorts(customers)
    idx = cohort_index_table(first, activity)
    counts = cohort_counts(idx, obs_end)
    ret = retention_matrix(counts)
    return {"first": first, "index_table": idx, "counts": counts, "retention": ret,
            "dropoff": dropoff_matrix(ret) if not ret.empty else ret, "insights": retention_insights(counts, ret)}


def build_heatmap(counts: pd.DataFrame, ret: pd.DataFrame) -> go.Figure:
    """Interactive retention heatmap: % in cells, tooltip with cohort, index, active customers, retention."""
    y = [d.strftime("%b %Y") for d in ret.index]
    x = [f"Month {i}" for i in ret.columns]
    text = [["" if pd.isna(v) else f"{v:.0f}%" for v in row] for row in ret.values]
    fig = go.Figure(go.Heatmap(
        z=ret.values, x=x, y=y, text=text, texttemplate="%{text}", customdata=counts.values, zmin=0, zmax=100,
        colorscale="RdYlGn", hoverongaps=False, colorbar=dict(title="Retention %"),
        hovertemplate="<b>Cohort:</b> %{y}<br><b>Cohort index:</b> %{x}<br><b>Active customers:</b> %{customdata:,.0f}"
                      "<br><b>Retention:</b> %{z:.1f}%<extra></extra>"))
    fig.update_yaxes(autorange="reversed"); fig.update_xaxes(side="top")
    return fig

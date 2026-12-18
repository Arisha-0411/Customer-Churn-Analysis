"""Customer Churn & Cohort Retention Analysis - Streamlit dashboard.   Run:  streamlit run app.py"""
from __future__ import annotations
import datetime as dt
import inspect
from pathlib import Path
import pandas as pd
import plotly.express as px
import streamlit as st

import churn_analysis as chn
import cohort_analysis as ca
import database as db
import recommendations as rec
import revenue_analysis as rev
import sql_queries as sq
from sql_queries import Filters

st.set_page_config(page_title="Customer Churn & Cohort Retention", page_icon="📉", layout="wide")
PAL = {"Dark": dict(bg="#0E1117", card="#171C26", text="#E6E9EF", muted="#9AA4B5", border="#2A3142", tpl="plotly_dark"),
       "Light": dict(bg="#F4F6FA", card="#FFFFFF", text="#1F2933", muted="#6B7785", border="#DDE3EC", tpl="plotly_white")}
# works on old and new Streamlit versions (use_container_width was replaced by width="stretch")
FW = {"width": "stretch"} if "width" in inspect.signature(st.plotly_chart).parameters else {"use_container_width": True}
ACCENT, GOOD, BAD = "#4C78E8", "#2E9E8A", "#E0555D"
PAGES = ["Dashboard Overview", "Customer Analysis", "Cohort Retention", "Revenue Analysis",
         "Business Insights & Recommendations", "Project Workflow", "Data & Export"]
P = PAL["Dark"]


def money(v): return f"${v:,.0f}"


def style(fig, h=360):
    """Apply a consistent look to every Plotly chart."""
    fig.update_layout(template=P["tpl"], height=h, margin=dict(l=10, r=10, t=50, b=10), paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="rgba(0,0,0,0)", font=dict(color=P["text"], family="Inter, Segoe UI, sans-serif"),
                      legend=dict(orientation="h", y=-0.2))
    return fig


def kpi(col, label, value, sub=""):
    col.markdown(f'<div class="kpi"><div class="label">{label}</div><div class="value">{value}</div>'
                 f'<div class="sub">{sub}&nbsp;</div></div>', unsafe_allow_html=True)


def show(fig, h=360):
    st.plotly_chart(style(fig, h), **FW)


# ------------------------------------------------------------------ pipeline (cached, filter-aware)
@st.cache_data(show_spinner="Running analysis...")
def run_pipeline(f: Filters, stamp: float) -> dict:
    """Run SQL + cohort + revenue + recommendation steps for the filtered customers."""
    conn = db.get_connection()
    try:
        r = {"customers": sq.run(conn, "customers", f), "activity": sq.run(conn, "activity", f),
             "obs_end": db.get_obs_end(conn), "meta": db.get_meta(conn), "kpis": chn.get_kpis(conn, f),
             "monthly_churn": chn.monthly_churn(conn, f), "signups": sq.run(conn, "signup_trend", f),
             "rev_trend": rev.revenue_trend(conn, f), "mrr_trend": rev.churn_mrr_trend(conn, f)}
        for d in ("subscription", "region", "contract", "payment"):
            r[f"by_{d}"] = chn.breakdown(conn, f, d)
    finally:
        conn.close()
    r["cohort"] = ca.run_cohort_analysis(r["customers"], r["activity"], r["obs_end"])
    r["revenue"] = rev.revenue_summary(r["kpis"])
    r["recs"] = rec.generate(r["kpis"], r["by_subscription"], r["by_region"], r["by_contract"], r["by_payment"],
                             r["customers"], r["cohort"])
    return r


@st.cache_data
def filter_options(stamp: float):
    conn = db.get_connection()
    try:
        lo, hi = conn.execute("SELECT MIN(Signup_Date), MAX(Signup_Date) FROM customers").fetchone()
        subs = [x[0] for x in conn.execute("SELECT DISTINCT Subscription_Type FROM customers ORDER BY 1")]
        regs = [x[0] for x in conn.execute("SELECT DISTINCT Region FROM customers ORDER BY 1")]
    finally:
        conn.close()
    return dt.date.fromisoformat(lo), dt.date.fromisoformat(hi), subs, regs


# ------------------------------------------------------------------ pages
def page_overview(r):
    k = r["kpis"]; st.title("Dashboard Overview")
    c = st.columns(3)
    kpi(c[0], "Total Customers", f"{k['total_customers']:,}"); kpi(c[1], "Active Customers", f"{k['active_customers']:,}")
    kpi(c[2], "Churned Customers", f"{k['churned_customers']:,}")
    c = st.columns(3)
    kpi(c[0], "Churn Rate", f"{k['churn_rate']:.1f}%", "churned / total customers")
    kpi(c[1], "Retention Rate", f"{k['retention_rate']:.1f}%", "active / total customers")
    kpi(c[2], "Est. Monthly Revenue Lost", money(k["mrr_lost"]), f"≈ {money(k['annualised_mrr_lost'])} per year")
    a, b = st.columns(2)
    with a:
        d = r["monthly_churn"]
        show(px.line(d, x="Month", y="churn_rate", markers=True, title="Monthly churn rate (%)", color_discrete_sequence=[BAD]))
    with b:
        show(px.bar(r["signups"], x="Month", y="new_customers", title="Monthly customer acquisition", color_discrete_sequence=[ACCENT]))
    st.caption(f"Average customer lifetime: {k['avg_lifetime_months']:.1f} months · Observation window ends {r['obs_end']}. "
               "Churn month = first month after a churned customer's last activity.")


def bar_churn(df, title):
    fig = px.bar(df, x="Segment", y="churn_rate", text="churn_rate", title=title, color_discrete_sequence=[BAD],
                 hover_data=["customers", "churned"])
    fig.update_traces(texttemplate="%{text:.1f}%"); fig.update_yaxes(title="Churn rate (%)"); fig.update_xaxes(title="")
    return fig


def page_customers(r):
    st.title("Customer Analysis"); k = r["kpis"]
    a, b, c = st.columns(3)
    with a:
        d = pd.DataFrame({"Status": ["Active", "Churned"], "Customers": [k["active_customers"], k["churned_customers"]]})
        show(px.pie(d, names="Status", values="Customers", hole=.55, title="Active vs churned", color="Status",
                    color_discrete_map={"Active": GOOD, "Churned": BAD}), 330)
    with b:
        show(px.pie(r["by_subscription"], names="Segment", values="customers", hole=.55, title="Customers by subscription type"), 330)
    with c:
        show(px.pie(r["by_contract"], names="Segment", values="customers", hole=.55, title="Customers by contract type"), 330)
    a, b = st.columns(2)
    with a: show(bar_churn(r["by_contract"], "Churn rate by contract type"))
    with b: show(bar_churn(r["by_region"], "Churn rate by region"))
    a, b = st.columns(2)
    with a: show(bar_churn(r["by_subscription"], "Churn rate by subscription type"))
    with b: show(bar_churn(r["by_payment"], "Churn rate by payment method"))
    show(px.area(r["signups"], x="Month", y="new_customers", title="Customer signup trend", color_discrete_sequence=[ACCENT]), 320)


def page_cohort(r):
    st.title("Cohort Retention"); c = r["cohort"]; counts, ret = c["counts"], c["retention"]; ins = c["insights"]
    if counts.empty:
        st.warning("No cohort data for the selected filters."); return
    t1, t2, t3, t4 = st.tabs(["Retention Heatmap", "Retention Trends & Cohort Comparison", "Retention Insights", "Calculation Steps"])
    with t1:
        show(ca.build_heatmap(counts, ret), 140 + 30 * len(ret))
        st.caption("Rows = cohort (signup month); columns = months since joining. Blank cells are months not yet observed "
                   "(not 0% retention). Hover for active customers.")
    with t2:
        if ins:
            cv = ins["curve"].reset_index(); cv.columns = ["Month", "Retention"]
            a, b = st.columns(2)
            with a: show(px.line(cv, x="Month", y="Retention", markers=True, title="Average retention by month since joining (weighted)",
                                 color_discrete_sequence=[ACCENT]).update_yaxes(title="Retention (%)", range=[0, 105]))
            with b: show(px.bar(ins["avg_drop"].reset_index().set_axis(["Month", "Drop"], axis=1), x="Month", y="Drop",
                                title="Average drop-off by month (pts)", color_discrete_sequence=[BAD]))
        labels = [d.strftime("%b %Y") for d in ret.index]
        pick = st.multiselect("Compare cohorts", labels, default=labels[:: max(1, len(labels) // 5)][:6])
        if pick:
            sel = ret.copy(); sel.index = labels; sel = sel.loc[pick].T; sel.index.name = "Month"
            show(px.line(sel, markers=True, title="Cohort comparison - retention %").update_yaxes(title="Retention (%)"), 400)
    with t3:
        st.subheader("Retention Insights")
        if not ins: st.info("Not enough observed months."); st.stop()
        a, b, c3 = st.columns(3)
        kpi(a, "Highest drop-off month", f"Month {ins['worst_idx'] - 1} → {ins['worst_idx']}", f"avg drop {ins['worst_drop']:.1f} pts")
        kpi(b, "Customers lost at that step", f"{ins['customers_lost']:,.0f}", "across observable cohorts")
        if ins["top_cell"]: kpi(c3, "Single worst cohort-month", ins["top_cell"][0], f"Month {ins['top_cell'][1]} · -{ins['top_cell'][2]:.1f} pts")
        a, b = st.columns(2)
        a.markdown(f"**Better retention cohorts** (avg Month 1-{ins['kmax']})")
        a.dataframe(ins["best"].round(1).rename("Avg retention %"), **FW)
        b.markdown(f"**Poor retention cohorts** (avg Month 1-{ins['kmax']})")
        b.dataframe(ins["poor"].round(1).rename("Avg retention %"), **FW)
        cv = ins["curve"]; last = cv.index[-1]
        st.markdown(f"**Trend:** weighted retention is {cv.get(1, float('nan')):.1f}% at Month 1"
                    + (f", {cv[3]:.1f}% at Month 3" if 3 in cv.index else "") + (f", {cv[6]:.1f}% at Month 6" if 6 in cv.index else "")
                    + f" and {cv[last]:.1f}% at Month {last}. Negative drop-off means customers returned after a quiet month.")
        dd = c["dropoff"].copy(); dd.index = [d.strftime("%b %Y") for d in dd.index]; dd.columns = [f"Month {i}" for i in dd.columns]
        with st.expander("Drop-off matrix (previous month retention − current month retention, pts)"):
            st.dataframe(dd.round(2), **FW)
    with t4:
        for i, (nm, df) in enumerate([("STEP 1 - Cohort identification", c["first"]), ("STEP 2 - Cohort index", c["index_table"]),
                                      ("STEP 3 - Active customer matrix", counts), ("STEP 4 - Retention % matrix", ret)], 1):
            with st.expander(nm, expanded=i == 1):
                st.dataframe(df.head(500) if i < 3 else df, **FW)


def page_revenue(r):
    st.title("Revenue Analysis"); v = r["revenue"]
    c = st.columns(4)
    kpi(c[0], "Total Revenue", money(v["total_revenue"]), "all customers, historical")
    kpi(c[1], "Churned Customers' Historical Revenue", money(v["historical_churned_revenue"]), f"{v['churned_share_of_revenue']:.1f}% of total")
    kpi(c[2], "Est. Monthly Revenue Lost (MRR)", money(v["mrr_lost"]), f"{v['mrr_lost_pct']:.1f}% of potential MRR")
    kpi(c[3], "Annualised MRR Lost", money(v["annualised_mrr_lost"]), f"avg churned plan ${v['avg_churned_charge']:.2f}/mo")
    st.markdown(f'<div class="note">{rev.EXPLANATION}</div>', unsafe_allow_html=True); st.write("")
    a, b = st.columns(2)
    with a: show(px.bar(r["by_subscription"], x="Segment", y="mrr_lost", title="MRR lost by subscription type", color_discrete_sequence=[BAD]))
    with b: show(px.bar(r["by_region"], x="Segment", y="mrr_lost", title="MRR lost by region", color_discrete_sequence=[BAD]))
    a, b = st.columns(2)
    with a: show(px.line(r["rev_trend"], x="Month", y="revenue", markers=True, title="Monthly revenue billed", color_discrete_sequence=[ACCENT]))
    with b:
        m = r["mrr_trend"]
        fig = px.bar(m, x="Month", y="mrr_lost", title="MRR lost per month & cumulative", color_discrete_sequence=[BAD])
        fig.add_scatter(x=m["Month"], y=m["cumulative_mrr_lost"], name="Cumulative", mode="lines", line=dict(color=ACCENT))
        show(fig)
    st.dataframe(r["by_subscription"].rename(columns={"Segment": "Subscription"}), **FW, hide_index=True)


def page_recs(r):
    st.title("Business Insights & Recommendations")
    st.caption("Generated by rules applied to the filtered, calculated results - nothing here is hardcoded.")
    if not r["recs"]: st.info("No significant issues detected for this selection.")
    col = {"High": BAD, "Medium": "#E8A33D", "Low": GOOD}
    for x in r["recs"]:
        st.markdown(f'<div class="rec" style="border-left-color:{col[x["severity"]]}"><h4>{x["problem"]} <small>· {x["severity"]} priority</small></h4>'
                    f'<div class="row"><span class="k">Supporting result:</span> {x["evidence"]}</div>'
                    f'<div class="row"><span class="k">Business impact:</span> {x["impact"]}</div>'
                    f'<div class="row"><span class="k">Suggested action:</span> {x["action"]}</div></div>', unsafe_allow_html=True)


def page_workflow(r):
    st.title("Project Workflow"); c = r["cohort"]; m = r["meta"]
    n = lambda df: f"{len(df):,} rows"
    stages = [
        ("Raw Customer Data", "CSV files loaded from /data.", "customers.csv, activity.csv", f"{m['customers']['rows_raw']:,} raw rows", pd.DataFrame([m["customers"]]).T.astype(str).rename(columns={0: "value"}) if m else None),
        ("Data Ingestion", "Read CSVs and store them in SQLite.", "CSV rows", "tables: customers, activity", pd.DataFrame([m["activity"]]).T.astype(str).rename(columns={0: "value"}) if m else None),
        ("Data Cleaning & Preprocessing", "Missing values, types, duplicates, validation.", "raw rows", f"{m['customers']['rows_clean']:,} clean customers", r["customers"].head(200)),
        ("Customer First Order Identification", "First signup date per unique Customer_ID.", "customers", n(c["first"]), c["first"].head(200)),
        ("Cohort Month Assignment", "Signup month = cohort.", "First_Order_Date", f"{c['first']['Cohort_Month'].nunique()} cohorts", c["first"].groupby("Cohort_Month").size().rename("Customers").reset_index()),
        ("Cohort Index Calculation", "(Year diff)×12 + (Month diff).", "activity + cohorts", n(c["index_table"]), c["index_table"].head(200)),
        ("Monthly Active Customer Calculation", "Unique active customers per cohort & index.", "cohort index table", f"{c['counts'].shape[0]}×{c['counts'].shape[1]} matrix", c["counts"]),
        ("Retention Percentage Calculation", "Active ÷ Month-0 active × 100.", "active matrix", "retention % matrix", c["retention"]),
        ("Cohort Retention Heatmap", "Interactive Plotly heatmap + drop-off.", "retention matrix", "heatmap & insights", c["dropoff"]),
        ("Churn & Revenue Loss Analysis", "SQL churn rates, MRR lost, historical revenue.", "filtered customers", f"{r['kpis']['churned_customers']:,} churned · {money(r['kpis']['mrr_lost'])} MRR lost", r["by_subscription"]),
        ("Business Insights & Recommendations", "Rules applied to computed results.", "all metrics", f"{len(r['recs'])} recommendations", pd.DataFrame(r["recs"])),
    ]
    for i, (nm, ex, inp, out, df) in enumerate(stages):
        ok = df is not None and len(df) > 0
        st.markdown(f'<div class="stage"><div class="t">{i + 1}. {nm} &nbsp; {"✅ Completed" if ok else "⚠️ No data"}</div>'
                    f'<div class="d">{ex}<br><b>Input:</b> {inp} &nbsp;|&nbsp; <b>Output:</b> {out}</div></div>', unsafe_allow_html=True)
        if df is not None and len(df):
            with st.expander(f"Inspect: {nm}"): st.dataframe(df, **FW)
        if i < len(stages) - 1: st.markdown('<div class="arrow">↓</div>', unsafe_allow_html=True)


def page_data(r):
    st.title("Data & Export")
    st.dataframe(r["customers"], **FW, hide_index=True)
    a, b = st.columns(2)
    a.download_button("⬇ Download filtered customers (CSV)", r["customers"].to_csv(index=False).encode(), "filtered_customers.csv", "text/csv")
    if not r["cohort"]["retention"].empty:
        b.download_button("⬇ Download retention matrix (CSV)", r["cohort"]["retention"].to_csv().encode(), "retention_matrix.csv", "text/csv")


# ------------------------------------------------------------------ main
def main():
    global P
    try:
        db.ensure_database()
    except Exception as exc:
        st.error(f"Could not prepare the database: {exc}"); st.stop()
    stamp = db.DB_PATH.stat().st_mtime
    with st.sidebar:
        st.markdown("## 📉 Churn Analytics")
        theme = st.radio("Theme", ["Dark", "Light"], horizontal=True)
        page = st.radio("Navigate", PAGES)
        st.divider(); st.markdown("**Filters**")
        lo, hi, subs, regs = filter_options(stamp)
        rng = st.date_input("Signup date range", (lo, hi), min_value=lo, max_value=hi)
        sel_s = st.multiselect("Subscription type", subs, default=subs)
        sel_r = st.multiselect("Region", regs, default=regs)
        with st.expander("Data management"):
            up = st.file_uploader("Upload customers CSV", type="csv")
            if up and st.button("Ingest uploaded file"):
                try:
                    p = Path(db.BASE / "data" / "uploaded.csv"); p.write_bytes(up.getvalue()); db.ingest(p, None)
                    st.cache_data.clear(); st.rerun()
                except Exception as exc: st.error(f"Ingestion failed: {exc}")
            if st.button("Reset to sample data"):
                from data_generator import generate_dataset
                generate_dataset(); db.ingest(db.CUSTOMERS_CSV, db.ACTIVITY_CSV); st.cache_data.clear(); st.rerun()
    P = PAL[theme]
    css = (Path(__file__).parent / "assets" / "style.css").read_text(encoding="utf-8")
    st.markdown(f"<style>:root{{--bg:{P['bg']};--card:{P['card']};--text:{P['text']};--muted:{P['muted']};--border:{P['border']};--accent:{ACCENT}}}{css}</style>", unsafe_allow_html=True)
    start, end = (rng if isinstance(rng, (tuple, list)) and len(rng) == 2 else (lo, hi))
    f = Filters(str(start), str(end), tuple(sel_s), tuple(sel_r))
    try:
        r = run_pipeline(f, stamp)
        if r["kpis"]["total_customers"] == 0:
            st.warning("No customers match the current filters."); return
        {"Dashboard Overview": page_overview, "Customer Analysis": page_customers, "Cohort Retention": page_cohort,
         "Revenue Analysis": page_revenue, "Business Insights & Recommendations": page_recs,
         "Project Workflow": page_workflow, "Data & Export": page_data}[page](r)
        st.sidebar.download_button("⬇ Download filtered data (CSV)", r["customers"].to_csv(index=False).encode(), "filtered_customers.csv", "text/csv")
    except Exception as exc:
        st.error(f"Something went wrong while building this page: {exc}"); st.exception(exc)


main()

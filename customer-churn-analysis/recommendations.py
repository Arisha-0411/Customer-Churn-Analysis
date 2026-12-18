"""Rule-based recommendation engine. Every item is generated from computed results; nothing is random or hardcoded."""
from __future__ import annotations
import pandas as pd


def _item(problem, evidence, impact, action, severity="Medium"):
    return {"problem": problem, "evidence": evidence, "impact": impact, "action": action, "severity": severity}


def _segment_rec(df, overall, kpis, label, action):
    d = df[df["customers"] >= 30]                       # ignore tiny segments
    if d.empty or overall <= 0:
        return None
    t = d.sort_values("churn_rate", ascending=False).iloc[0]
    if t["churn_rate"] < overall * 1.10 or t["churn_rate"] - overall < 1:
        return None
    share = t["mrr_lost"] / kpis["mrr_lost"] * 100 if kpis["mrr_lost"] else 0
    return _item(f"High churn in {label} '{t['Segment']}'",
                 f"Churn rate {t['churn_rate']:.1f}% vs {overall:.1f}% overall ({int(t['churned'])} of {int(t['customers'])} customers).",
                 f"${t['mrr_lost']:,.0f} MRR lost from this segment ({share:.0f}% of all MRR lost).",
                 action.format(seg=t["Segment"]), "High" if t["churn_rate"] >= overall * 1.3 else "Medium")


def generate(kpis, by_sub, by_region, by_contract, by_pay, customers, cohort) -> list[dict]:
    recs, overall = [], kpis["churn_rate"]
    if kpis["total_customers"] == 0:
        return recs
    ins = cohort.get("insights")
    if ins:                                              # retention drop-off point
        w = ins["worst_idx"]
        early = w <= 2
        recs.append(_item(
            "Weak customer onboarding - steepest retention drop is early in the lifecycle" if early
            else f"Mid-lifecycle disengagement around Month {w}",
            f"Average retention falls {ins['worst_drop']:.1f} pts from Month {w-1} to Month {w} - the largest monthly drop-off"
            f" (Month 1 retention across cohorts: {ins['curve'].get(1, float('nan')):.1f}%).",
            f"About {ins['customers_lost']:,.0f} customers were lost at this single step across observable cohorts.",
            "Improve onboarding: guided setup, welcome sequence, first-30-day check-ins and usage nudges." if early else
            f"Launch an engagement / renewal campaign timed just before Month {w} (offers, feature education, support outreach).",
            "High"))
    for df, label, act in [
        (by_sub, "subscription type", "Review pricing and benefits of the '{seg}' plan; test bundles or entry-level discounts."),
        (by_region, "region", "Investigate customer satisfaction, support quality and local competition in the '{seg}' region."),
        (by_contract, "contract type", "Incentivise moves from '{seg}' to longer contracts (discounts, loyalty perks)."),
        (by_pay, "payment method", "Reduce payment friction for '{seg}' users: nudge to auto-pay and fix failed-payment flows.")]:
        r = _segment_rec(df, overall, kpis, label, act)
        if r:
            recs.append(r)
    if len(customers) >= 100:                            # high-paying churners
        q = customers["Monthly_Charges"].quantile(0.75)
        hi = customers[customers["Monthly_Charges"] >= q]
        hi_rate = (hi["Customer_Status"] == "Churned").mean() * 100
        if hi_rate > overall * 1.05 or kpis["avg_churned_charge"] > kpis["avg_active_charge"] * 1.05:
            recs.append(_item("High-paying customers churn disproportionately",
                              f"Top-quartile payers (>= ${q:.2f}/mo) churn at {hi_rate:.1f}% vs {overall:.1f}% overall; "
                              f"churned customers pay ${kpis['avg_churned_charge']:.2f}/mo vs ${kpis['avg_active_charge']:.2f} for active.",
                              f"Each lost high-value customer removes more MRR; total MRR lost is ${kpis['mrr_lost']:,.0f}.",
                              "Create personalised retention programs: account managers, loyalty rewards, proactive outreach.", "High"))
    if ins and ins.get("best_ts") is not None:           # best cohort
        b = ins["best_ts"]; lab = b.strftime("%b %Y")
        ids = cohort["first"].loc[cohort["first"]["Cohort_Month"] == b, "Customer_ID"]
        sub = customers[customers["Customer_ID"].isin(ids)]
        m2m_c = (sub["Contract_Type"] == "Month-to-Month").mean() * 100
        m2m_a = (customers["Contract_Type"] == "Month-to-Month").mean() * 100
        recs.append(_item(f"Best-performing cohort: {lab} (replicate what worked)",
                          f"Avg Month 1-{ins['kmax']} retention {ins['best'].iloc[0]:.1f}% - the highest. "
                          f"Its Month-to-Month share is {m2m_c:.0f}% vs {m2m_a:.0f}% overall; top plan: {sub['Subscription_Type'].mode().iat[0]}.",
                          "Replicating its acquisition mix and campaigns can lift retention of future cohorts.",
                          f"Review what changed in {lab} (channels, promotions, onboarding) and apply it to later cohorts.", "Low"))
    return recs

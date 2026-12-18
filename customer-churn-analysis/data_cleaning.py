"""Data cleaning & validation. Every function returns (clean_df, report) so the dashboard can show what changed."""
from __future__ import annotations
import numpy as np
import pandas as pd

REQUIRED = ["Customer_ID", "Signup_Date", "Last_Activity_Date", "Subscription_Type", "Monthly_Charges", "Total_Revenue",
            "Customer_Status", "Payment_Method", "Contract_Type", "Region", "Tenure_Months"]
CATEGORICAL = ["Subscription_Type", "Payment_Method", "Contract_Type", "Region"]


def clean_customers(raw: pd.DataFrame):
    """Check missing values, fix types, drop duplicates, validate business rules."""
    missing_cols = [c for c in REQUIRED if c not in raw.columns]
    if missing_cols:
        raise ValueError(f"Dataset is missing required columns: {missing_cols}")
    df = raw[REQUIRED].copy()
    rep = {"rows_raw": int(len(df))}
    # 1. whitespace / blanks
    for c in df.select_dtypes(include="object").columns:
        df[c] = df[c].apply(lambda v: v.strip() if isinstance(v, str) else v)
    df = df.replace({"": np.nan})
    rep["missing_values_found"] = {k: int(v) for k, v in df.isna().sum().items() if v}
    # 2. data types (invalid values become NaN, counted)
    na_before = df.isna().sum()
    for c in ["Signup_Date", "Last_Activity_Date"]:
        df[c] = pd.to_datetime(df[c], errors="coerce")
    for c in ["Monthly_Charges", "Total_Revenue", "Tenure_Months"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["Customer_Status"] = df["Customer_Status"].astype("string").str.title()
    df.loc[~df["Customer_Status"].isin(["Active", "Churned"]), "Customer_Status"] = pd.NA
    df["Customer_Status"] = df["Customer_Status"].astype(object)
    rep["invalid_type_values_coerced"] = int((df.isna().sum() - na_before).clip(lower=0).sum())
    # 3. rows that cannot be repaired
    key = ["Customer_ID", "Signup_Date", "Last_Activity_Date", "Customer_Status"]
    n = len(df); df = df.dropna(subset=key); rep["dropped_missing_key_fields"] = n - len(df)
    # 4. impute repairable fields
    for c in CATEGORICAL:
        df[c] = df[c].fillna("Unknown")
    med = df.groupby("Subscription_Type")["Monthly_Charges"].transform("median")
    df["Monthly_Charges"] = df["Monthly_Charges"].fillna(med).fillna(df["Monthly_Charges"].median())
    # 5. duplicates
    n = len(df); df = df.drop_duplicates(); df = df.drop_duplicates("Customer_ID", keep="first")
    rep["duplicates_removed"] = n - len(df)
    # 6. business-rule validation
    n = len(df)
    df = df[(df["Last_Activity_Date"] >= df["Signup_Date"]) & (df["Monthly_Charges"] > 0)]
    rep["dropped_invalid_records"] = n - len(df)
    span = ((df["Last_Activity_Date"].dt.year - df["Signup_Date"].dt.year) * 12
            + df["Last_Activity_Date"].dt.month - df["Signup_Date"].dt.month + 1)
    df["Tenure_Months"] = df["Tenure_Months"].fillna(span).round().astype(int)
    df["Total_Revenue"] = df["Total_Revenue"].fillna(df["Monthly_Charges"] * df["Tenure_Months"])
    df = df[df["Total_Revenue"] >= 0]
    for c in ["Signup_Date", "Last_Activity_Date"]:
        df[c] = df[c].dt.strftime("%Y-%m-%d")
    rep["rows_clean"] = int(len(df))
    return df.reset_index(drop=True), rep


def infer_activity(customers: pd.DataFrame) -> pd.DataFrame:
    """Fallback when no activity file exists: assume activity in every month from signup to last activity."""
    rows = []
    for cid, s, l in zip(customers["Customer_ID"], customers["Signup_Date"], customers["Last_Activity_Date"]):
        rows += [(cid, str(p)) for p in pd.period_range(pd.Timestamp(s), pd.Timestamp(l), freq="M")]
    return pd.DataFrame(rows, columns=["Customer_ID", "Activity_Month"])


def clean_activity(act: pd.DataFrame, customers: pd.DataFrame):
    """Normalise months, drop orphans/duplicates, and enforce: signup month is always an active month."""
    rep = {"rows_raw": int(len(act))}
    a = act[["Customer_ID", "Activity_Month"]].dropna().copy()
    a["Activity_Month"] = pd.to_datetime(a["Activity_Month"], errors="coerce").dt.strftime("%Y-%m")
    a = a.dropna()
    n = len(a); a = a[a["Customer_ID"].isin(customers["Customer_ID"])]; rep["orphan_rows_removed"] = n - len(a)
    sign = customers[["Customer_ID", "Signup_Date"]].assign(S=lambda d: d["Signup_Date"].str[:7])
    a = a.merge(sign[["Customer_ID", "S"]], on="Customer_ID")
    n = len(a); a = a[a["Activity_Month"] >= a["S"]]; rep["before_signup_removed"] = n - len(a)
    a = a[["Customer_ID", "Activity_Month"]]
    n = len(a); a = a.drop_duplicates(); rep["duplicates_removed"] = n - len(a)
    sg = sign.rename(columns={"S": "Activity_Month"})[["Customer_ID", "Activity_Month"]]
    a = pd.concat([a, sg]).drop_duplicates()
    rep["rows_clean"] = int(len(a))
    return a.sort_values(["Customer_ID", "Activity_Month"]).reset_index(drop=True), rep

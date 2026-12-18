"""SQLite storage + ingestion pipeline (CSV -> clean -> SQLite)."""
from __future__ import annotations
import argparse, json, sqlite3
from pathlib import Path
import pandas as pd
from data_cleaning import clean_customers, clean_activity, infer_activity

BASE = Path(__file__).resolve().parent
DB_PATH = BASE / "data" / "churn.db"
CUSTOMERS_CSV = BASE / "data" / "customers.csv"
ACTIVITY_CSV = BASE / "data" / "activity.csv"


def get_connection(db_path: Path = DB_PATH) -> sqlite3.Connection:
    return sqlite3.connect(str(db_path))


def ingest(customers_csv=CUSTOMERS_CSV, activity_csv=None, db_path: Path = DB_PATH) -> dict:
    """Import CSV(s), clean/validate, and (re)build the SQLite tables. Returns the ingestion report."""
    try:
        raw = pd.read_csv(customers_csv, dtype={"Customer_ID": str})
    except Exception as exc:
        raise RuntimeError(f"Could not read {customers_csv}: {exc}") from exc
    cust, rep = clean_customers(raw)
    if activity_csv and Path(activity_csv).exists():
        act_raw, src = pd.read_csv(activity_csv, dtype=str), Path(activity_csv).name
    else:
        act_raw, src = infer_activity(cust), "inferred from Signup/Last_Activity dates"
    act, arep = clean_activity(act_raw, cust)
    report = {"customers": rep, "activity": {**arep, "source": src}}
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    try:
        with conn:
            cust.to_sql("customers", conn, if_exists="replace", index=False)
            act.to_sql("activity", conn, if_exists="replace", index=False)
            pd.DataFrame([{"key": "report", "value": json.dumps(report)}]).to_sql("meta", conn, if_exists="replace", index=False)
            conn.execute("CREATE INDEX IF NOT EXISTS ix_c_id ON customers(Customer_ID)")
            conn.execute("CREATE INDEX IF NOT EXISTS ix_c_signup ON customers(Signup_Date)")
            conn.execute("CREATE INDEX IF NOT EXISTS ix_a_id ON activity(Customer_ID)")
    finally:
        conn.close()
    return report


def ensure_database() -> None:
    """Make sure data + DB exist so the app works immediately on first run."""
    ok = False
    if DB_PATH.exists():
        c = get_connection()
        try:
            ok = c.execute("SELECT name FROM sqlite_master WHERE name='customers'").fetchone() is not None
        finally:
            c.close()
    if not ok:
        if not CUSTOMERS_CSV.exists():
            from data_generator import generate_dataset
            generate_dataset()
        ingest(CUSTOMERS_CSV, ACTIVITY_CSV if ACTIVITY_CSV.exists() else None)


def get_meta(conn) -> dict:
    row = conn.execute("SELECT value FROM meta WHERE key='report'").fetchone()
    return json.loads(row[0]) if row else {}


def get_obs_end(conn) -> str:
    """Last observed month ('YYYY-MM') = end of the observation window."""
    return conn.execute("SELECT MAX(Activity_Month) FROM activity").fetchone()[0]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Ingest a customer CSV into SQLite")
    ap.add_argument("--csv", default=str(CUSTOMERS_CSV)); ap.add_argument("--activity", default=None)
    a = ap.parse_args()
    if not Path(a.csv).exists():
        from data_generator import generate_dataset; generate_dataset()
    act = a.activity or (str(ACTIVITY_CSV) if Path(a.csv) == CUSTOMERS_CSV else None)
    print(json.dumps(ingest(a.csv, act), indent=2))

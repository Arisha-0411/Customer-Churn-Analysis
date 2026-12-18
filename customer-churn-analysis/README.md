# Customer Churn & Cohort Retention Analysis

Interactive analytics app: raw customer data → SQLite → SQL churn metrics → cohort retention → revenue-loss → rule-based business recommendations.
Stack: Python, Pandas, NumPy, SQL (SQLite), Streamlit, Plotly. Sample data (6,000 customers) is included and the app also self-builds it on first run.

## Run (Windows / VS Code / any OS)
1. Install Python 3.10+ and open this folder in VS Code (or a terminal).
2. `python -m venv .venv` then `.venv\Scripts\activate` (macOS/Linux: `source .venv/bin/activate`)
3. `pip install -r requirements.txt`
4. `streamlit run app.py` → opens http://localhost:8501
Shortcut on Windows: double-click `run_app.bat`. In VS Code: Run & Debug → "Streamlit: app.py".

Optional: `python data_generator.py` (regenerate data) · `python database.py` (re-ingest CSV → SQLite).
Use your own data: upload a CSV in the sidebar ("Data management") with the 11 required columns; monthly activity is then inferred from Signup/Last_Activity dates.

## Architecture
| File | Role |
|---|---|
| `data_generator.py` | Synthetic data: `customers.csv` + `activity.csv` (monthly activity, with gaps) |
| `data_cleaning.py` | Missing values, types, duplicates, validation |
| `database.py` | CSV → clean → SQLite (`customers`, `activity`, `meta`) |
| `sql_queries.py` | All SQL (filter-aware CTE `f`) |
| `churn_analysis.py` / `revenue_analysis.py` | Churn KPIs, MRR lost vs historical revenue |
| `cohort_analysis.py` | Steps 1-5: cohort → index → counts → retention → drop-off + heatmap |
| `recommendations.py` | Rule engine: problem → evidence → impact → action |
| `app.py`, `assets/style.css` | Streamlit UI, dark/light theme, filters, exports |

## Business rules (important)
- **Active customer** = has an activity record in that month (not "not churned").
- **Cohort** = signup month; **Cohort_Index** = (ActYear−CohortYear)×12 + (ActMonth−CohortMonth). Signup month is always Month 0 → 100%.
- **Unobserved future months are blank (NaN), never 0%.**
- **Retention %** = active in month k ÷ active in month 0 × 100. **Drop-off** = previous − current retention (negative = customers returned).
- **Churn rate** = churned ÷ total customers. **Monthly churn** = churned in month ÷ customers at risk at start of month; churn month = month after last activity.
- **Historical revenue** of churned customers = already collected (not a loss). **Estimated MRR lost** = Σ Monthly_Charges of churned customers (×12 = annualised). Each customer is counted once.

## Key insights on the sample data (all computed, will change with filters)
Churn 41.3%; ~$113.5K MRR lost (~$1.36M/yr); steepest drop-off is Month 0→1 (~19 pts → onboarding); Month-to-Month, Basic plan, South region and Electronic Check payers churn most.

## Resume description
Built an end-to-end Customer Churn & Cohort Retention analytics app (Python, SQL/SQLite, Pandas, Streamlit, Plotly) on 6,000 customers: automated ingestion/cleaning, 12+ SQL KPIs, monthly cohort retention heatmap with drop-off detection, MRR-loss quantification, and a rule-based recommendation engine; identified onboarding as the largest churn driver (~19-pt Month-1 drop) and Month-to-Month contracts at 56% churn.

## Interview Q&A
1. **What is a cohort?** Customers grouped by a shared start period (signup month), tracked over months since joining.
2. **Churn rate vs retention rate?** Churned/total vs active/total; they sum to 100% for a fixed customer set.
3. **Why not treat non-churned customers as active every month?** Customers can skip months; retention must be based on real activity records.
4. **How do you handle incomplete cohorts?** Months beyond the observation end are NaN, not 0%, otherwise recent cohorts look falsely bad.
5. **Historical revenue vs MRR lost?** Past collected revenue vs forward-looking recurring revenue that disappeared.
6. **How did you avoid double counting?** Unique Customer_ID, de-duplicated activity (customer, month), one row per customer in revenue sums.
7. **Why SQLite + parameterised queries?** Lightweight local storage; bound parameters prevent injection and make filters safe.
8. **How do filters stay consistent?** Every query starts from one filtered CTE; cohort/revenue/recommendations are recomputed from it (cached by filter values).
9. **What does negative drop-off mean?** Customers returned after a quiet month (reactivation).
10. **How would you extend it?** Add a churn prediction model, survival curves (Kaplan-Meier), CLV, and scheduled data refresh.

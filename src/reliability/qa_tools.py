"""Read-only DuckDB tools for the question-answering agent (scripts/ask.py).

The agent sees a fixed set of result tables (CSV files in results/ and tableau/), loaded into a DuckDB file that is
then reopened read-only with all file access disabled: queries can read these tables and nothing else, and cannot
write anything. Each tool returns plain text, which goes back to the model as the tool result.
"""

from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[2]
MAX_ROWS = 50
SAMPLE_ROWS = 3

# Table name -> source CSV (relative to the repo root) and a description shown to the model.
# Model names: tables marked "full model names" prefix HGST/WDC/TOSHIBA models (e.g. "WDC WUH721414ALE6L4");
# model_quarter_afr uses short names without the prefix (e.g. "WUH721414ALE6L4"). Seagate names never have a prefix.
TABLES = {
    "fleet_reliability": {
        "path": "tableau/extract_fleet_reliability.csv",
        "description": (
            "One row per data-drive model, whole window Q3 2023-Q2 2026. drives, drive_days, failures; raw_afr = "
            "Backblaze-formula AFR % per year; bayes_afr = hierarchical Bayesian posterior median AFR % with 90% "
            "credible interval bayes_afr_lo/bayes_afr_hi and interval_width; shape_k and hazard_shape "
            "(increasing / constant / decreasing) from a Weibull fit, NULL for models with fewer than 30 failures. "
            "Full model names."
        ),
    },
    "model_quarter_afr": {
        "path": "tableau/extract_model_quarter_afr.csv",
        "description": (
            "One row per data-drive model per quarter (quarter like 'Q1_2024'). drive_count, drive_days, failures, "
            "afr_pct (Backblaze formula: failures / (drive_days / 365) * 100), mean_age_years. To get AFR over "
            "several quarters, sum failures and drive_days first; do not average afr_pct. Short model names."
        ),
    },
    "survival_curves": {
        "path": "tableau/extract_survival_curves.csv",
        "description": (
            "Kaplan-Meier survival by drive age in years, with right-censoring and delayed entry. level is 'model' "
            "(models with >= 500 drives) or 'manufacturer'; name is the model or manufacturer. survival = probability "
            "of surviving to that age, 95% CI ci_lower/ci_upper, at_risk = drives under observation at that age; "
            "drives and failures are totals for the group. Full model names."
        ),
    },
    "weibull_by_model": {
        "path": "results/phase4/weibull_by_model.csv",
        "description": (
            "Weibull lifetime fit per model with at least 30 failures (right-censoring, delayed entry). shape_k with "
            "95% interval shape_lo95/shape_hi95 (k < 1 decreasing hazard / early-life failures, k > 1 wear-out), "
            "scale_years, hazard_shape label, entry_age_median and exit_age_max in years. Full model names."
        ),
    },
    "ew_metrics": {
        "path": "results/phase5/metrics_30d.csv",
        "description": (
            "Early warning, 30-day horizon, held-out test period 2025-07-01 to 2026-06-30, whole fleet. One row per alert model (simple_rule = "
            "any of SMART 5/187/188/197/198 raw nonzero; logistic; lightgbm) per alert budget (budget_per_1000 = "
            "alerts per 1,000 drive-days; matches_rule_budget marks the budget equal to the simple rule's). "
            "Drive-day metrics: pr_auc, recall, precision, false_alarms_per_1000. Drive-level: failed_drives, "
            "failed_drives_alerted, healthy_drives_alerted, healthy_alerted_per_1000_drive_years, median_lead_days, "
            "share_failed_alerted_1d/7d/30d_ahead."
        ),
    },
    "ew_metrics_by_manufacturer": {
        "path": "results/phase5/metrics_by_manufacturer_30d.csv",
        "description": (
            "Same metrics as ew_metrics (test period 2025-07-01 to 2026-06-30), per alert model (column 'model') and manufacturer, at the simple rule's "
            "alert budget only. SMART 187/188 are effectively reported by Seagate drives only."
        ),
    },
    "ew_tradeoff": {
        "path": "results/phase5/tradeoff_30d.csv",
        "description": (
            "Early warning, 30-day horizon, test period 2025-07-01 to 2026-06-30: one row per alert model per alert budget (budget_per_1000 alerts per "
            "1,000 drive-days) with recall, precision and false_alarms_per_1000 (drive-day level). The simple rule "
            "has a single row at its own budget."
        ),
    },
    "ew_lead_times": {
        "path": "results/phase5/lead_times_30d.csv",
        "description": (
            "One row per drive that failed in the test period (2025-07-01 to 2026-06-30); no failure dates. Columns simple_rule, logistic, lightgbm = days "
            "between that alert model's first alert and the failure, at the simple rule's alert budget; NULL = "
            "never alerted (missed). any_signal = 1 if any critical SMART attribute became nonzero before failure."
        ),
    },
    "ew_feature_importance": {
        "path": "results/phase5/feature_importance_30d.csv",
        "description": (
            "LightGBM feature importance for the 30-day early-warning model: feature name, gain, gain_share "
            "(share of total gain). Features: SMART attribute current value, 7/30-day change, and *_ever "
            "(attribute ever nonzero)."
        ),
    },
}


def open_db(db_path: Path) -> duckdb.DuckDBPyConnection:
    """Load every table into a fresh DuckDB file, then reopen it read-only with file access disabled."""
    db_path = Path(db_path)
    db_path.unlink(missing_ok=True)
    with duckdb.connect(str(db_path)) as con:
        for name, t in TABLES.items():
            con.execute(f"CREATE TABLE {name} AS SELECT * FROM read_csv_auto(?)", [str(ROOT / t["path"])])
    return duckdb.connect(
        str(db_path),
        read_only=True,
        config={"enable_external_access": False, "lock_configuration": True},
    )


def _format(columns, rows) -> str:
    lines = [" | ".join(columns)]
    lines += [" | ".join("" if v is None else str(v) for v in row) for row in rows]
    return "\n".join(lines)


def list_tables(con: duckdb.DuckDBPyConnection) -> str:
    lines = []
    for name, t in TABLES.items():
        n = con.execute(f"SELECT count(*) FROM {name}").fetchone()[0]
        lines.append(f"{name} ({n} rows): {t['description']}")
    return "\n".join(lines)


def describe_table(con: duckdb.DuckDBPyConnection, table: str) -> str:
    if table not in TABLES:
        return f"ERROR: unknown table '{table}'. Tables: {', '.join(TABLES)}"
    cols = con.execute(f"DESCRIBE {table}").fetchall()  # (name, type, null, key, default, extra)
    n = con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
    cur = con.execute(f"SELECT * FROM {table} LIMIT {SAMPLE_ROWS}")
    sample = _format([d[0] for d in cur.description], cur.fetchall())
    return (
        f"{table} ({n} rows): {TABLES[table]['description']}\n\n"
        "Columns:\n" + "\n".join(f"  {c[0]} {c[1]}" for c in cols) + f"\n\nSample rows:\n{sample}"
    )


def run_sql(con: duckdb.DuckDBPyConnection, sql: str) -> str:
    """Run a query; return at most MAX_ROWS rows, or the error text so the model can fix the query."""
    try:
        cur = con.execute(sql)
        if cur.description is None:
            return "Statement ran; it returned no rows."
        rows = cur.fetchmany(MAX_ROWS + 1)
    except duckdb.Error as e:
        return f"ERROR: {e}"
    out = _format([d[0] for d in cur.description], rows[:MAX_ROWS])
    if len(rows) > MAX_ROWS:
        out += f"\n(truncated: only the first {MAX_ROWS} rows are shown; aggregate or filter to see the rest)"
    return out

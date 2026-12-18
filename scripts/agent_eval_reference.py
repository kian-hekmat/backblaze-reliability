"""Reference answers for the agent eval questions (docs/AGENT_EVAL.md), computed in pandas from the same CSVs
the agent queries, independently of its DuckDB tools. Writes results/agent_eval/reference_answers.json.

    uv run python scripts/agent_eval_reference.py
"""

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "agent_eval" / "reference_answers.json"


def main():
    fr = pd.read_csv(ROOT / "tableau/extract_fleet_reliability.csv")
    wb = pd.read_csv(ROOT / "results/phase4/weibull_by_model.csv")
    lt = pd.read_csv(ROOT / "results/phase5/lead_times_30d.csv")
    n_failed = len(lt)
    ref = {}

    top = fr[fr.drives >= 5000].sort_values("bayes_afr", ascending=False).iloc[0]
    ref["Q1"] = {"model": top.model, "drives": int(top.drives), "bayes_afr": round(top.bayes_afr, 2),
                 "bayes_afr_lo": round(top.bayes_afr_lo, 2), "bayes_afr_hi": round(top.bayes_afr_hi, 2),
                 "wrong_if_no_filter": fr.sort_values("bayes_afr", ascending=False).iloc[0].model,
                 "wrong_if_no_filter_drives": int(fr.sort_values("bayes_afr", ascending=False).iloc[0].drives)}

    ref["Q2"] = {m: {"missed": int(lt[m].isna().sum()),
                     "missed_with_no_signal": int((lt[lt[m].isna()].any_signal == 0).sum())}
                 for m in ("lightgbm", "logistic", "simple_rule")}  # lightgbm is the answer; others are wrong-column checks

    ref["Q3"] = {"failed_drives": n_failed,
                 "rule_7d": int((lt.simple_rule >= 7).sum()),
                 "lightgbm_7d": int((lt.lightgbm >= 7).sum()),
                 "both_7d": int(((lt.simple_rule >= 7) & (lt.lightgbm >= 7)).sum()),
                 "wrong_rule_gt7": int((lt.simple_rule > 7).sum()), "wrong_lightgbm_gt7": int((lt.lightgbm > 7).sum())}

    ref["Q4"] = {m: {"never_flagged": int(lt[m].isna().sum()), "pct": round(lt[m].isna().mean() * 100, 1)}
                 for m in ("lightgbm", "simple_rule")}

    ref["Q5"] = {"models": len(wb), "min_failures": int(wb.failures.min()),
                 "decreasing": int((wb.hazard_shape == "decreasing").sum()),
                 "shape_k_below_1": int((wb.shape_k < 1).sum())}

    t = lt[lt.manufacturer == "Toshiba"]
    ref["Q6"] = {"toshiba_failed_test_period": len(t), "no_signal": int((t.any_signal == 0).sum()),
                 "pct": round((t.any_signal == 0).mean() * 100, 1)}

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(ref, indent=2) + "\n")
    print(json.dumps(ref, indent=2))


if __name__ == "__main__":
    main()

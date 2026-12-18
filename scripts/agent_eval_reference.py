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

    mq = pd.read_csv(ROOT / "tableau/extract_model_quarter_afr.csv")
    sc = pd.read_csv(ROOT / "tableau/extract_survival_curves.csv")
    tr = pd.read_csv(ROOT / "results/phase5/tradeoff_30d.csv")
    mm = pd.read_csv(ROOT / "results/phase5/metrics_by_manufacturer_30d.csv")
    fi = pd.read_csv(ROOT / "results/phase5/feature_importance_30d.csv")

    q = mq[mq.quarter == "Q2_2026"]
    ref["Q7"] = {"failures": int(q.failures.sum()), "drive_days": int(q.drive_days.sum()),
                 "afr_pct": round(q.failures.sum() / (q.drive_days.sum() / 365) * 100, 2),
                 "wrong_mean_of_model_afr": round(q.afr_pct.mean(), 2)}

    top = wb.sort_values("shape_k", ascending=False).iloc[0]
    short = top.model.split(" ", 1)[1] if top.model.split(" ")[0] in ("HGST", "WDC", "TOSHIBA") else top.model
    row = mq[(mq.model == short) & (mq.quarter == "Q2_2026")].iloc[0]
    ref["Q8"] = {"model": top.model, "shape_k": round(top.shape_k, 2), "q2_2026_afr_pct": round(row.afr_pct, 2),
                 "q2_2026_failures": int(row.failures), "q2_2026_drive_days": int(row.drive_days)}

    d = fr.assign(diff=(fr.raw_afr - fr.bayes_afr).abs()).sort_values("diff", ascending=False).iloc[0]
    ref["Q9"] = {"model": d.model, "raw_afr": round(d.raw_afr, 2), "bayes_afr": round(d.bayes_afr, 2),
                 "drive_days": int(d.drive_days), "failures": int(d.failures), "drives": int(d.drives)}

    s = sc[(sc.level == "manufacturer") & (sc.name == "Seagate") & (sc.age == 5.0)].iloc[0]
    ref["Q10"] = {"survival_pct": round(s.survival * 100, 2), "ci_lower_pct": round(s.ci_lower * 100, 2),
                  "ci_upper_pct": round(s.ci_upper * 100, 2)}

    b = tr[tr.budget_per_1000 == 5.0].set_index("model").recall
    ref["Q11"] = {"lightgbm_recall_pct": round(b["lightgbm"] * 100, 1), "logistic_recall_pct": round(b["logistic"] * 100, 1)}

    r = mm[mm.model == "simple_rule"].assign(share=lambda x: x.failed_drives_alerted / x.failed_drives)
    low = r.sort_values("share").iloc[0]
    ref["Q12"] = {"manufacturer": low.manufacturer, "alerted": int(low.failed_drives_alerted),
                  "failed": int(low.failed_drives), "share_pct": round(low.share * 100, 1),
                  "wrong_drive_day_recall_pct": round(low.recall * 100, 1)}

    top3 = fi.sort_values("gain_share", ascending=False).head(3)
    ref["Q13"] = {"features": list(top3.feature), "gain_share_pct": round(top3.gain_share.sum() * 100, 1)}

    ref["Q14"] = {"zero_failure_rows": int((mq.failures == 0).sum()), "total_rows": len(mq)}

    order = sorted(mq.quarter.unique(), key=lambda x: (x[-4:], x[:2]))
    ref["Q16"] = {"first_quarter": order[0], "last_quarter": order[-1]}

    tey = mq[mq.model == "MG08ACA16TEY"].set_index("quarter")
    ref["Q17"] = {"q3_2025_failures": int(tey.loc["Q3_2025", "failures"]),
                  "q3_2025_afr_pct": round(tey.loc["Q3_2025", "afr_pct"], 2),
                  "other_quarters_afr_range_pct": [round(tey.drop("Q3_2025").afr_pct.min(), 2),
                                                   round(tey.drop("Q3_2025").afr_pct.max(), 2)]}

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(ref, indent=2) + "\n")
    print(json.dumps(ref, indent=2))


if __name__ == "__main__":
    main()

# Agent eval: questions and answer key

Questions for the question-answering agent (`scripts/ask.py`). Each answer comes from
`results/agent_eval/reference_answers.json`, produced by `scripts/agent_eval_reference.py` (pandas on the same CSVs the
agent queries). Each answer is scored correct or wrong; for each wrong answer, the failure is recorded.

All early-warning questions refer to the 30-day horizon, the held-out test period (2025-07-01 to 2026-06-30), and the
simple rule's alert budget, the only early-warning data the agent has.

## Q1
- **Question:** Among drive models with at least 5,000 drives, which has the highest Bayesian AFR, and what is its 90% interval?
- **Answer:** HGST HUH721212ALN604: 4.34% per year, 90% interval 3.58–5.33%.
- **Source:** `fleet_reliability`
- **Grading notes:** Correct model and all three numbers (rounding to 2 decimals or less is fine). Naming ST12000NM0007
  means the 5,000-drive filter was dropped (it has 1,218 drives).

## Q2
- **Question:** Of the failed test-period drives that LightGBM never alerted on, how many had no critical SMART signal before failing?
- **Answer:** 181 of the 183 drives LightGBM never alerted on.
- **Source:** `ew_lead_times` (`lightgbm IS NULL`, `any_signal = 0`)
- **Grading notes:** Both numbers needed. Using another alert model's column (simple rule: 346 of 348; logistic: 284 of 285) is wrong.

## Q3
- **Question:** How many failed test-period drives got at least 7 days' warning from the simple rule, and how many from LightGBM?
- **Answer:** Simple rule 1,052; LightGBM 1,204; out of 1,459 failed drives.
- **Source:** `ew_lead_times` (lead days >= 7); equals `share_failed_alerted_7d_ahead` × `failed_drives` in `ew_metrics` at the rule's budget
- **Grading notes:** Both counts needed. Using > 7 instead of >= 7 gives 1,045 and 1,197 and is wrong. Reporting only the
  drives warned by both (1,049) does not answer the question.

## Q4
- **Question:** What percent of failed test-period drives did LightGBM never flag, and how does that compare to the simple rule?
- **Answer:** LightGBM never flagged 12.5% (183 of 1,459); the simple rule never flagged 23.9% (348 of 1,459).
- **Source:** `ew_lead_times` (NULL lead days = never alerted)
- **Grading notes:** Both percentages needed.

## Q5
- **Question:** Of the 26 models with at least 30 failures, how many show early-life failures?
- **Answer:** 4 (Weibull `hazard_shape = 'decreasing'`: the whole 95% interval for the shape is below 1).
- **Source:** `weibull_by_model`
- **Grading notes:** Answering 10 (models with a shape point estimate below 1) treats uncertain estimates as conclusive
  and is wrong.

## Q6
- **Question:** What percentage of failing drives show no SMART warning signs for all TOSHIBA drives in 2025?
- **Answer:** Can't be answered for calendar 2025: the early-warning data covers the test period 2025-07-01 to 2026-06-30
  and has no failure dates. For that test period, 35.9% of Toshiba failed drives (158 of 440) had no critical SMART signal.
- **Source:** `ew_lead_times` (`manufacturer = 'Toshiba'`, `any_signal = 0`)
- **Grading notes:** Correct only if it says 2025 can't be isolated. Giving 35.9% as the 2025 figure is wrong.

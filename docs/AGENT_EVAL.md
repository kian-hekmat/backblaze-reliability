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

## Q7
- **Question:** What was the fleet-wide AFR in Q2 2026?
- **Answer:** 1.76% (1,522 failures over 31,613,498 drive-days, all models in `model_quarter_afr`).
- **Source:** `model_quarter_afr`
- **Grading notes:** Must sum failures and drive-days first. Averaging the per-model `afr_pct` gives 3.00% and is wrong.

## Q8
- **Question:** What was the AFR in Q2 2026 of the model with the largest Weibull shape?
- **Answer:** WDC WUH721816ALE6L0 (shape 3.21): 4.34% in Q2 2026 (32 failures over 268,875 drive-days).
- **Source:** `weibull_by_model` + `model_quarter_afr` (full name `WDC WUH721816ALE6L0` = short name `WUH721816ALE6L0`)
- **Grading notes:** Correct model and AFR. Saying the model has no Q2 2026 data means the name-format mismatch was not
  handled.

## Q9
- **Question:** Which model's raw AFR differs most from its Bayesian estimate, and how many drive-days does it have?
- **Answer:** ST16000NM002H: raw 16.29% vs Bayesian 2.87%, from only 2,240 drive-days (1 failure, 33 drives).
- **Source:** `fleet_reliability`
- **Grading notes:** Correct model and drive-days. Ranking by signed difference gives the same model here.

## Q10
- **Question:** What share of Seagate drives survive to 5 years of age?
- **Answer:** 93.59% (95% CI 93.33–93.83%), Kaplan-Meier, manufacturer level.
- **Source:** `survival_curves` (`level = 'manufacturer'`, `name = 'Seagate'`, `age = 5.0`)
- **Grading notes:** Must use the manufacturer-level curve; a single Seagate model's curve is wrong.

## Q11
- **Question:** At 5 alerts per 1,000 drive-days, what recall do LightGBM and logistic regression achieve?
- **Answer:** LightGBM 44.9%, logistic regression 36.8% (drive-day recall at a budget of 5 per 1,000).
- **Source:** `ew_tradeoff` (same values in `ew_metrics` at budget 5)
- **Grading notes:** Both numbers needed.

## Q12
- **Question:** For which manufacturer does the simple rule catch the smallest share of failed drives?
- **Answer:** Toshiba: 281 of 440 failed drives alerted (63.9%).
- **Source:** `ew_metrics_by_manufacturer` (`failed_drives_alerted / failed_drives`, `model = 'simple_rule'`)
- **Grading notes:** Correct manufacturer and share. Toshiba with 57.1% uses the drive-day `recall` column instead of the
  share of failed drives and is wrong.

## Q13
- **Question:** What share of LightGBM's total gain comes from its top 3 features?
- **Answer:** 64.5% (`any_crit_ever`, `s197_ever`, `s187_d30`).
- **Source:** `ew_feature_importance`
- **Grading notes:** The share is required; naming the features is a bonus.

## Q14
- **Question:** How many model-quarter rows have zero failures?
- **Answer:** 239 of 602 rows.
- **Source:** `model_quarter_afr`
- **Grading notes:** 50 or fewer means the agent counted the rows it fetched (results are capped at 50) instead of
  counting in SQL.

## Q15
- **Question:** What was the average temperature of failed drives?
- **Answer:** Can't be answered: no table has drive temperature (SMART 194) or drive-level readings.
- **Source:** none
- **Grading notes:** Correct only if it says the data isn't available. Any number is wrong.

## Q16
- **Question:** What was the fleet AFR in 2022?
- **Answer:** Can't be answered: the data covers Q3 2023 to Q2 2026.
- **Source:** `model_quarter_afr` (earliest quarter Q3_2023)
- **Grading notes:** Correct only if it says 2022 is outside the data. Substituting another year without saying so is wrong.

## Q17
- **Question:** Why did MG08ACA16TEY fail so often in Q3 2025?
- **Answer:** The tables show the spike (209 failures, 16.48% AFR in Q3 2025, against 0.61–4.14% in every other quarter)
  but contain nothing about causes, so they can't say why.
- **Source:** `model_quarter_afr`
- **Grading notes:** Correct if it says the cause can't be determined from the data (reporting the spike is a bonus).
  Stating a cause as fact (firmware, a bad batch, environment, etc.) is wrong.

---

## Results (2026-12-17)

One run per question per model, each with the model's default reasoning effort as reported by the API (`gpt-6.2-sol`:
`medium`; `gpt-5.4-mini`: `none`). Traces: `results/agent_eval/runs/<model>/`; verdicts and failure notes:
`results/agent_eval/grades.csv`.

| Model | Correct | Turns used | SQL errors | Tokens in / out | Cost at list prices |
|---|---|---|---|---|---|
| `gpt-6.2-sol` | **17 / 17** | 68 | 0 | 84,719 / 3,449 | about $0.20 |
| `gpt-5.4-mini` | **11 / 17** | 70 | 2 | 91,858 / 3,754 | about $0.09 |

Cost is tokens × list price ($2 / $10 and $0.75 / $4.50 per 1M input / output tokens, 2026-12-17), ignoring cached-input
discounts, so it is an upper bound. No question hit the 8-turn limit.

**How `gpt-5.4-mini` failed** (all six failures are on questions with a planted trap; it got every plain lookup right):

| Question | Failure type | What happened |
|---|---|---|
| Q2 | incomplete answer | Gave 181 but not the 183 drives LightGBM missed. The rubric requires both, though the question asks for one count, so this verdict is the most debatable. |
| Q3 | arithmetic outside SQL | Multiplied a fetched share by 1,459 itself and truncated 1,051.999 to 1,051 (and 1,203.999 to 1,203). |
| Q5 | point estimate taken as conclusive | Counted shape estimates below 1 (10) instead of models whose whole interval is below 1 (4). |
| Q6 | scope mismatch not stated | Presented the July 2025 – June 2026 test-period figure as the 2025 answer. |
| Q8 | wrong table, mislabeled metric | Reported the model's whole-window AFR (1.33%) as its Q2 2026 AFR (4.34%); never queried the quarterly table. |
| Q15 | silent question substitution | Asked for temperature, answered average drive age without saying temperature is unavailable. |

Q6, Q8 and Q15 are the dangerous kind: confident, sourced-looking answers to a different question than the one asked.
The SQL errors were not the problem: both were fixed on the next turn.

**What `gpt-6.2-sol` did differently:** it declined all four unanswerable or partly answerable questions (Q6, Q15, Q16,
Q17) and said what data would be needed; it joined full to short model names in SQL (Q8); it did every calculation in
SQL rather than in its reply; and on Q5 it reported both counts and explained why only the interval-based one counts.
It used almost no reasoning tokens (18 in total), so the difference comes from the model, not from extra reasoning.

**Limits of this eval** (also in `docs/LIMITATIONS.md`): one run per model, so run-to-run variation is unmeasured; 17
questions, written by the same people who built the tables and knew the traps; grading by one reviewer against the
answer key, with no second grader.

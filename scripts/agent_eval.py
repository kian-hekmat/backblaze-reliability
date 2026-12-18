"""Run the agent on every question in docs/AGENT_EVAL.md and save the traces for grading.

    uv run --env-file .env python scripts/agent_eval.py --model gpt-6.2-sol

Writes results/agent_eval/runs/<model>/<Qn>.json (full trace) and summary.csv (one row per question). Grading is
done separately against the answer key in docs/AGENT_EVAL.md and recorded in results/agent_eval/grades.csv.
"""

import argparse
import csv
import json
import re
import sys
from pathlib import Path

from openai import OpenAI

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ask import EFFORT, MAX_STEPS, run_agent  # noqa: E402

from reliability import qa_tools  # noqa: E402

QUESTIONS = qa_tools.ROOT / "docs" / "AGENT_EVAL.md"
RUNS = qa_tools.ROOT / "results" / "agent_eval" / "runs"


def load_questions(path: Path = QUESTIONS) -> dict[str, str]:
    """Question id -> question text, from the '## Qn' sections and their '**Question:**' lines."""
    text = path.read_text()
    return dict(re.findall(r"^## (Q\d+)\n- \*\*Question:\*\* (.+)$", text, flags=re.MULTILINE))


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--model", required=True)
    p.add_argument("--effort", default=EFFORT)
    p.add_argument("--only", help="comma-separated question ids, e.g. Q1,Q7")
    args = p.parse_args()

    questions = load_questions()
    if args.only:
        questions = {q: questions[q] for q in args.only.split(",")}
    out_dir = RUNS / args.model
    out_dir.mkdir(parents=True, exist_ok=True)
    client = OpenAI()

    rows = []
    for qid, question in questions.items():
        con = qa_tools.open_db(qa_tools.ROOT / "data" / f"qa_eval_{args.model}.duckdb")  # fresh database per question
        trace = run_agent(question, client, args.model, con, MAX_STEPS, args.effort)
        con.close()
        trace["id"] = qid
        (out_dir / f"{qid}.json").write_text(json.dumps(trace, indent=2) + "\n")
        rows.append({
            "id": qid, "stop": trace["stop"], "steps": trace["steps_used"],
            "tool_calls": len(trace["tool_calls"]), "sql_errors": sum(c["error"] for c in trace["tool_calls"]),
            "input_tokens": trace["input_tokens"], "output_tokens": trace["output_tokens"],
            "reasoning_tokens": trace["reasoning_tokens"], "effort_applied": trace["effort_applied"],
            "answer": (trace["answer"] or "").replace("\n", " "),
        })
        print(f"{qid}: stop={trace['stop']} steps={trace['steps_used']} errors={rows[-1]['sql_errors']}", file=sys.stderr)

    if not args.only:
        with open(out_dir / "summary.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=rows[0].keys())
            w.writeheader()
            w.writerows(rows)
    print(f"input tokens {sum(r['input_tokens'] for r in rows)}, output tokens {sum(r['output_tokens'] for r in rows)}",
          file=sys.stderr)


if __name__ == "__main__":
    main()

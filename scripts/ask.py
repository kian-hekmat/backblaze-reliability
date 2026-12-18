"""Ask a question about the project's results; an OpenAI model answers by querying the result tables.

    uv run --env-file .env python scripts/ask.py "Which drive model has the highest Bayesian AFR?"

Needs OPENAI_API_KEY and OPENAI_MODEL in .env (or pass --model). Uses the Responses API: in Chat Completions,
newer models reject function tools combined with reasoning. The loop: send the conversation and tool definitions,
run any function calls the model makes, append the results, repeat until the model answers without calling a tool
or MAX_STEPS model turns have been used.
"""

import argparse
import json
import os
import sys
from pathlib import Path

from openai import OpenAI

from reliability import qa_tools

MAX_STEPS = 8
EFFORT = None  # None = the model's default reasoning effort; pass --effort to set it
DB_PATH = qa_tools.ROOT / "data" / "qa.duckdb"

SYSTEM = """You answer questions about a reliability analysis of Backblaze's public hard-drive data \
(Q3 2023 - Q2 2026), using only the result tables available through your tools.
Find the relevant table with list_tables and describe_table, then query it with run_sql (DuckDB SQL, read-only, \
at most 50 rows returned). If a query returns an error, fix it and retry.
Base every number on a query result; never estimate. If the tables cannot answer the question, say so and say \
what is missing.
Answer in a few sentences: the number(s) with units, and the table(s) they came from."""

TOOLS = [
    {
        "type": "function",
        "name": "list_tables",
        "description": "List the available tables with row counts and a description of each.",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "type": "function",
        "name": "describe_table",
        "description": "Show a table's columns and types, plus a few sample rows.",
        "parameters": {
            "type": "object",
            "properties": {"table": {"type": "string", "description": "Table name from list_tables."}},
            "required": ["table"],
        },
    },
    {
        "type": "function",
        "name": "run_sql",
        "description": "Run one read-only DuckDB SQL query. Returns at most 50 rows, or the error message.",
        "parameters": {
            "type": "object",
            "properties": {"sql": {"type": "string", "description": "A single SQL query."}},
            "required": ["sql"],
        },
    },
]


def call_tool(con, name: str, arguments: str) -> str:
    try:
        args = json.loads(arguments or "{}")
    except json.JSONDecodeError as e:
        return f"ERROR: tool arguments are not valid JSON: {e}"
    if name == "list_tables":
        return qa_tools.list_tables(con)
    if name == "describe_table":
        return qa_tools.describe_table(con, args.get("table", ""))
    if name == "run_sql":
        return qa_tools.run_sql(con, args.get("sql", ""))
    return f"ERROR: unknown tool '{name}'"


def run_agent(question: str, client, model: str, con, max_steps: int = MAX_STEPS, effort: str | None = EFFORT) -> dict:
    """Run the tool loop for one question. Returns a trace: every tool call, the answer, and token usage."""
    items = [{"role": "user", "content": question}]  # the conversation, as Responses API input items
    trace = {"question": question, "model": model, "effort": effort, "tool_calls": [], "answer": None,
             "effort_applied": None, "stop": "step_limit", "steps_used": 0, "input_tokens": 0, "output_tokens": 0, "reasoning_tokens": 0}
    extra = {"reasoning": {"effort": effort}} if effort else {}

    for step in range(1, max_steps + 1):
        resp = client.responses.create(model=model, instructions=SYSTEM, input=items, tools=TOOLS, **extra)
        trace["steps_used"] = step
        trace["effort_applied"] = resp.reasoning.effort if resp.reasoning else None  # what the API actually used
        trace["input_tokens"] += resp.usage.input_tokens
        trace["output_tokens"] += resp.usage.output_tokens  # includes reasoning tokens
        trace["reasoning_tokens"] += resp.usage.output_tokens_details.reasoning_tokens

        calls = [item for item in resp.output if item.type == "function_call"]
        if not calls:
            trace["answer"] = resp.output_text
            trace["stop"] = "answered"
            trace["status"] = resp.status
            return trace

        items += resp.output  # keep the model's reasoning and function-call items in the conversation
        for c in calls:
            result = call_tool(con, c.name, c.arguments)
            items.append({"type": "function_call_output", "call_id": c.call_id, "output": result})
            trace["tool_calls"].append({"step": step, "tool": c.name, "arguments": c.arguments,
                                        "result": result, "error": result.startswith("ERROR:")})
    return trace


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("question")
    p.add_argument("--model", default=os.environ.get("OPENAI_MODEL"))
    p.add_argument("--max-steps", type=int, default=MAX_STEPS)
    p.add_argument("--effort", default=EFFORT,
                   choices=["none", "minimal", "low", "medium", "high", "xhigh", "max"])
    p.add_argument("--trace", type=Path, help="write the full trace as JSON to this file")
    args = p.parse_args()
    if not args.model:
        p.error("set OPENAI_MODEL in .env or pass --model")

    con = qa_tools.open_db(DB_PATH)
    trace = run_agent(args.question, OpenAI(), args.model, con, args.max_steps, args.effort)

    for c in trace["tool_calls"]:
        status = c["result"].splitlines()[0] if c["error"] else f"{len(c['result'].splitlines())} lines"
        print(f"[{c['step']}] {c['tool']} {c['arguments']} -> {status}", file=sys.stderr)
    print(f"model={trace['model']} effort={trace['effort_applied']} stop={trace['stop']} steps={trace['steps_used']} "
          f"tokens={trace['input_tokens']} in / {trace['output_tokens']} out "
          f"({trace['reasoning_tokens']} reasoning)\n", file=sys.stderr)
    print(trace["answer"] or "(no answer: step limit reached)")
    if args.trace:
        args.trace.write_text(json.dumps(trace, indent=2))


if __name__ == "__main__":
    main()

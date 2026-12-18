"""Ask a question about the project's results; an OpenAI model answers by querying the result tables.

    uv run --env-file .env python scripts/ask.py "Which drive model has the highest Bayesian AFR?"

Needs OPENAI_API_KEY and OPENAI_MODEL in .env (or pass --model). The loop: send the conversation and tool
definitions, run any tool calls the model makes, append the results, repeat until the model answers without
calling a tool or MAX_STEPS model turns have been used.
"""

import argparse
import json
import os
import sys
from pathlib import Path

from openai import OpenAI

from reliability import qa_tools

MAX_STEPS = 8
# Reasoning effort is sent only when given: in Chat Completions, gpt-5.4-mini and gpt-6.2-sol reject function tools
# combined with an explicit reasoning_effort (400 error, 2026-12-17). None = use the model's default.
EFFORT = None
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
        "function": {
            "name": "list_tables",
            "description": "List the available tables with row counts and a description of each.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "describe_table",
            "description": "Show a table's columns and types, plus a few sample rows.",
            "parameters": {
                "type": "object",
                "properties": {"table": {"type": "string", "description": "Table name from list_tables."}},
                "required": ["table"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_sql",
            "description": "Run one read-only DuckDB SQL query. Returns at most 50 rows, or the error message.",
            "parameters": {
                "type": "object",
                "properties": {"sql": {"type": "string", "description": "A single SQL query."}},
                "required": ["sql"],
            },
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
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}]
    trace = {"question": question, "model": model, "effort": effort, "tool_calls": [], "answer": None,
             "stop": "step_limit", "steps_used": 0, "prompt_tokens": 0, "completion_tokens": 0}

    for step in range(1, max_steps + 1):
        extra = {"reasoning_effort": effort} if effort else {}
        resp = client.chat.completions.create(model=model, messages=messages, tools=TOOLS, **extra)
        trace["steps_used"] = step
        if resp.usage:
            trace["prompt_tokens"] += resp.usage.prompt_tokens
            trace["completion_tokens"] += resp.usage.completion_tokens
        choice = resp.choices[0]
        msg = choice.message

        if not msg.tool_calls:
            trace["answer"] = msg.content
            trace["stop"] = "answered"
            trace["finish_reason"] = choice.finish_reason
            return trace

        messages.append({
            "role": "assistant",
            "content": msg.content,
            "tool_calls": [
                {"id": c.id, "type": "function",
                 "function": {"name": c.function.name, "arguments": c.function.arguments}}
                for c in msg.tool_calls
            ],
        })
        for c in msg.tool_calls:
            result = call_tool(con, c.function.name, c.function.arguments)
            messages.append({"role": "tool", "tool_call_id": c.id, "content": result})
            trace["tool_calls"].append({"step": step, "tool": c.function.name, "arguments": c.function.arguments,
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
    print(f"model={trace['model']} effort={trace['effort']} stop={trace['stop']} steps={trace['steps_used']} "
          f"tokens={trace['prompt_tokens']} in / {trace['completion_tokens']} out\n", file=sys.stderr)
    print(trace["answer"] or "(no answer: step limit reached)")
    if args.trace:
        args.trace.write_text(json.dumps(trace, indent=2))


if __name__ == "__main__":
    main()

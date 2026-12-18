"""The agent loop in scripts/ask.py, driven by a scripted fake Responses API client (no API calls)."""

import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ask  # noqa: E402
from reliability import qa_tools  # noqa: E402


def function_call(call_id, name, arguments):
    return NS(type="function_call", call_id=call_id, name=name, arguments=arguments)


def reply(text=None, calls=()):
    output = [NS(type="reasoning")] + list(calls) + ([NS(type="message")] if text else [])
    return NS(output=output, output_text=text or "", status="completed", reasoning=NS(effort="medium"),
              usage=NS(input_tokens=100, output_tokens=10, output_tokens_details=NS(reasoning_tokens=4)))


class FakeClient:
    """Returns the scripted replies in order and records the input items and options sent on each call."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.sent = []
        self.responses = NS(create=self.create)

    def create(self, model, instructions, input, tools, **kwargs):
        self.sent.append(list(input))
        self.kwargs = kwargs
        return self.replies.pop(0)


@pytest.fixture(scope="module")
def con(tmp_path_factory):
    c = qa_tools.open_db(tmp_path_factory.mktemp("qa") / "qa.duckdb")
    yield c
    c.close()


def test_tool_result_goes_back_then_answer(con):
    call = function_call("c1", "run_sql", '{"sql": "SELECT count(*) AS n FROM fleet_reliability"}')
    client = FakeClient([reply(calls=[call]), reply(text="66 models.")])
    trace = ask.run_agent("How many models?", client, "m", con)
    assert trace["answer"] == "66 models." and trace["stop"] == "answered" and trace["steps_used"] == 2
    second = client.sent[1]
    assert second[-1] == {"type": "function_call_output", "call_id": "c1", "output": "n\n66"}
    assert call in second and second[1].type == "reasoning"  # model's own items are sent back
    assert trace["input_tokens"] == 200 and trace["output_tokens"] == 20 and trace["reasoning_tokens"] == 8
    assert client.kwargs == {} and trace["effort"] is None  # no effort sent unless asked for
    assert trace["effort_applied"] == "medium"  # the effort the API reports it used


def test_effort_is_sent_when_given(con):
    client = FakeClient([reply(text="done")])
    trace = ask.run_agent("q", client, "m", con, effort="low")
    assert client.kwargs == {"reasoning": {"effort": "low"}} and trace["effort"] == "low"


def test_sql_error_is_sent_back_and_flagged(con):
    client = FakeClient([
        reply(calls=[function_call("c1", "run_sql", '{"sql": "SELECT nope FROM fleet_reliability"}')]),
        reply(text="done"),
    ])
    trace = ask.run_agent("q", client, "m", con)
    assert trace["tool_calls"][0]["error"]
    assert client.sent[1][-1]["output"].startswith("ERROR:")


def test_parallel_calls_each_get_a_result(con):
    client = FakeClient([
        reply(calls=[function_call("a", "list_tables", "{}"),
                     function_call("b", "describe_table", '{"table": "ew_tradeoff"}')]),
        reply(text="done"),
    ])
    ask.run_agent("q", client, "m", con)
    assert [i["call_id"] for i in client.sent[1][-2:]] == ["a", "b"]


def test_stops_at_step_limit(con):
    client = FakeClient([reply(calls=[function_call(f"c{i}", "list_tables", "{}")]) for i in range(3)])
    trace = ask.run_agent("q", client, "m", con, max_steps=3)
    assert trace["stop"] == "step_limit" and trace["answer"] is None and trace["steps_used"] == 3


def test_bad_arguments_and_unknown_tool_are_errors(con):
    assert ask.call_tool(con, "run_sql", "{not json").startswith("ERROR:")
    assert ask.call_tool(con, "drop_everything", "{}").startswith("ERROR: unknown tool")


def test_eval_questions_parse():
    import agent_eval
    qs = agent_eval.load_questions()
    assert list(qs) == [f"Q{i}" for i in range(1, len(qs) + 1)] and len(qs) == 17
    assert all(q.strip() and not q.startswith("*") for q in qs.values())

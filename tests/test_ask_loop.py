"""The agent loop in scripts/ask.py, driven by a scripted fake client (no API calls)."""

import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ask  # noqa: E402
from reliability import qa_tools  # noqa: E402


def tool_call(id_, name, arguments):
    return NS(id=id_, function=NS(name=name, arguments=arguments))


def reply(content=None, tool_calls=None):
    msg = NS(content=content, tool_calls=tool_calls)
    return NS(choices=[NS(message=msg, finish_reason="stop" if not tool_calls else "tool_calls")],
              usage=NS(prompt_tokens=100, completion_tokens=10))


class FakeClient:
    """Returns the scripted replies in order and records the messages sent on each call."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.sent = []
        self.chat = NS(completions=NS(create=self.create))

    def create(self, model, messages, tools, **kwargs):
        self.sent.append([dict(m) for m in messages])
        self.kwargs = kwargs
        return self.replies.pop(0)


@pytest.fixture(scope="module")
def con(tmp_path_factory):
    c = qa_tools.open_db(tmp_path_factory.mktemp("qa") / "qa.duckdb")
    yield c
    c.close()


def test_tool_result_goes_back_then_answer(con):
    client = FakeClient([
        reply(tool_calls=[tool_call("c1", "run_sql", '{"sql": "SELECT count(*) AS n FROM fleet_reliability"}')]),
        reply(content="66 models."),
    ])
    trace = ask.run_agent("How many models?", client, "m", con)
    assert trace["answer"] == "66 models." and trace["stop"] == "answered" and trace["steps_used"] == 2
    tool_msg = client.sent[1][-1]
    assert tool_msg == {"role": "tool", "tool_call_id": "c1", "content": "n\n66"}
    assert client.sent[1][-2]["tool_calls"][0]["id"] == "c1"
    assert trace["prompt_tokens"] == 200 and trace["completion_tokens"] == 20
    assert client.kwargs == {} and trace["effort"] is None  # no effort sent unless asked for


def test_sql_error_is_sent_back_and_flagged(con):
    client = FakeClient([
        reply(tool_calls=[tool_call("c1", "run_sql", '{"sql": "SELECT nope FROM fleet_reliability"}')]),
        reply(content="done"),
    ])
    trace = ask.run_agent("q", client, "m", con)
    assert trace["tool_calls"][0]["error"]
    assert client.sent[1][-1]["content"].startswith("ERROR:")


def test_parallel_calls_each_get_a_result(con):
    client = FakeClient([
        reply(tool_calls=[tool_call("a", "list_tables", "{}"),
                          tool_call("b", "describe_table", '{"table": "ew_tradeoff"}')]),
        reply(content="done"),
    ])
    ask.run_agent("q", client, "m", con)
    assert [m["tool_call_id"] for m in client.sent[1][-2:]] == ["a", "b"]


def test_stops_at_step_limit(con):
    client = FakeClient([reply(tool_calls=[tool_call(f"c{i}", "list_tables", "{}")]) for i in range(3)])
    trace = ask.run_agent("q", client, "m", con, max_steps=3)
    assert trace["stop"] == "step_limit" and trace["answer"] is None and trace["steps_used"] == 3


def test_bad_arguments_and_unknown_tool_are_errors(con):
    assert ask.call_tool(con, "run_sql", "{not json").startswith("ERROR:")
    assert ask.call_tool(con, "drop_everything", "{}").startswith("ERROR: unknown tool")


def test_effort_is_sent_when_given(con):
    client = FakeClient([reply(content="done")])
    trace = ask.run_agent("q", client, "m", con, effort="low")
    assert client.kwargs == {"reasoning_effort": "low"} and trace["effort"] == "low"

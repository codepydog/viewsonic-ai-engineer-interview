import asyncio

import pytest
from google.genai import errors
from google.genai.models import AsyncModels

from backend.agent.agent import AgentError, ask, get_history, list_sessions
from tests.fixtures.questions import FOLLOW_UP, SETUP
from tests.fixtures.responses import reply, simulate, tool


def _ask(settings, question=SETUP, user="alice"):
    return asyncio.run(ask(question, "display", user, settings, lambda _: None))


class TestGrounding:
    def test_follow_up_reads_source_and_persists_verified_passage(self, settings, monkeypatch):
        path = "manuals/EX100.md"
        generate = simulate(
            monkeypatch,
            reply("clarify_model"),
            tool("search_content", query="EX100"),
            tool("read_file", path=path),
            reply(
                "answer",
                "Select HDMI using the input button.",
                [{"path": path, "start_line": 12, "end_line": 12}],
            ),
        )
        assert "model" in _ask(settings).content
        answer = _ask(settings, FOLLOW_UP)
        assert answer.sources[0].passage == "Press the input button to select HDMI."
        assert answer.metrics["tool_calls"] == 2
        assert answer.metrics["model_calls"] == 3
        assert answer.metrics["output_tokens"] == 21
        assert answer.metrics["input_tokens"] == 30
        follow_up = generate.await_args_list[1].kwargs
        assert SETUP in str(follow_up["contents"])
        assert follow_up["config"].thinking_config.thinking_level == "MINIMAL"
        assert {tool.name for tool in follow_up["config"].tools[0].function_declarations} == {
            "search_content",
            "list_files",
            "read_file",
        }
        history = get_history("display", "alice", settings)
        assert len(history) == 4
        assert history[-1]["sources"] == [answer.sources[0].model_dump()]
        assert list_sessions("alice", settings)[0]["title"] == SETUP
        assert get_history("display", "bob", settings) is None
        assert not list_sessions("bob", settings)
        with pytest.raises(AgentError):
            _ask(settings, user="bob")
        assert generate.await_count == 4

    def test_unsupported_answer_uses_fixed_response(self, settings, monkeypatch):
        simulate(monkeypatch, tool("search_content", query="ZZ999"), reply("not_found", "42"))
        answer = _ask(settings, "What is the weight of the ZZ999?")
        assert "couldn't find" in answer.content
        assert not answer.sources

    def test_rejects_existing_but_unread_source(self, settings, monkeypatch):
        path = "manuals/EX100.md"
        simulate(
            monkeypatch,
            tool("read_file", path=path, start_line=11, end_line=12),
            reply("answer", "Invented", [{"path": path, "start_line": 13, "end_line": 13}]),
        )
        with pytest.raises(AgentError) as exc:
            _ask(settings)
        assert exc.value.code == "invalid_citation"
        assert not get_history("display", "alice", settings)


class TestFailures:
    @pytest.mark.parametrize(
        "steps",
        [
            (),
            (tool("read_file", path="manuals/missing.md"), tool("search_content", query="EX100")),
            (tool("search_content", query="EX100"), tool("read_file", path="manuals/missing.md")),
        ],
    )
    def test_incomplete_search_is_not_a_negative_answer(self, settings, monkeypatch, steps):
        simulate(monkeypatch, *steps, reply("not_found"))
        with pytest.raises(AgentError) as exc:
            _ask(settings)
        assert exc.value.code == "search"

    @pytest.mark.parametrize("status, expected", [(429, "rate_limited"), (503, "unavailable")])
    def test_model_failure(self, settings, monkeypatch, status, expected):
        error_cls = errors.ServerError if status >= 500 else errors.ClientError
        generate = simulate(monkeypatch, error_cls(status, {"error": {"message": "failed"}}))
        with pytest.raises(AgentError) as exc:
            _ask(settings)
        assert exc.value.code == expected
        assert generate.await_count == 1
        assert not list_sessions("alice", settings)

    def test_cancel_slow_request(self, settings, monkeypatch):
        async def slow(*args, **kwargs):
            await asyncio.sleep(15)

        monkeypatch.setattr(AsyncModels, "generate_content", slow)
        settings.timeout = 0.3
        with pytest.raises(AgentError) as exc:
            _ask(settings)
        assert exc.value.code == "timeout"

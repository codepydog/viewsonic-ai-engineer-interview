import asyncio
import json
from unittest.mock import Mock
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from google.genai.models import AsyncModels

from backend.agent import agent
from backend.api.main import create_app
from tests.fixtures.questions import FOLLOW_UP, INVALID, SETUP
from tests.fixtures.responses import reply, simulate, tool


def ask(client, question, session_id=None):
    response = client.post("/api/ask", json={"question": question, "session_id": session_id})
    assert response.status_code == 200
    assert "application/x-ndjson" in response.headers["content-type"]
    return [json.loads(line) for line in response.iter_lines()]


class TestConversation:
    def test_reopen_conversation_and_reject_access_from_another_browser(
        self, client, settings, monkeypatch
    ):
        path = "manuals/EX100.md"
        generate = simulate(
            monkeypatch,
            reply("clarify_model"),
            tool("read_file", path=path),
            reply(
                "answer",
                "Press the input button.",
                [{"path": path, "start_line": 12, "end_line": 12}],
            ),
        )
        assert client.get("/api/sessions").json() == []
        first = ask(client, SETUP)[-1]
        session = first["session_id"]
        assert UUID(session)
        messages = ask(client, FOLLOW_UP, session)
        assert all(m["type"] == "status" for m in messages[:-1])
        assert messages[-1]["sources"][0]["passage"] == "Press the input button to select HDMI."
        assert messages[-1]["metrics"]["model_calls"] == 2
        url = "/api/sessions/" + session
        with TestClient(create_app(settings)) as other:
            assert other.get("/api/sessions").json() == []
            assert other.get(url).status_code == 404
            assert (
                other.post("/api/ask", json={"question": SETUP, "session_id": session}).status_code
                == 404
            )
            other.cookies.update(client.cookies)
            assert other.get("/api/sessions").json()[0]["id"] == session
            history = other.get(url).json()["messages"]
            assert len(history) == 4
            assert history[-1]["sources"] == messages[-1]["sources"]
        assert generate.await_count == 3


class TestModelSettings:
    @pytest.mark.parametrize("server_key", ["", "server-demo-key"])
    def test_tab_key_is_request_scoped(self, client, settings, monkeypatch, server_key):
        settings.api_key = server_key
        tab_key = "temporary-demo-key"
        model = Mock(wraps=agent._Gemini)
        monkeypatch.setattr(agent, "_Gemini", model)
        simulate(monkeypatch, reply("clarify_model"), reply("clarify_model"))
        response = client.post(
            "/api/ask", json={"question": SETUP}, headers={"Authorization": f"Bearer {tab_key}"}
        )
        answer = json.loads(response.text.splitlines()[-1])
        assert answer["type"] == "answer"
        assert model.call_args.kwargs["api_key"] == tab_key
        assert tab_key not in response.text
        history = client.get("/api/sessions/" + answer["session_id"])
        assert history.status_code == 200
        assert tab_key not in history.text
        assert tab_key.encode() not in settings.chat_db.read_bytes()
        assert client.get("/api/health").json() == {
            "model": settings.model,
            "documents": 1,
            "configured": bool(server_key),
        }

        if server_key:
            assert ask(client, SETUP)[-1]["type"] == "answer"
            assert model.call_args.kwargs["api_key"] == server_key
        else:
            assert client.post("/api/ask", json={"question": SETUP}).status_code == 503
            model.assert_called_once()

    def test_invalid_override_does_not_use_server_key(self, client, monkeypatch):
        generate = simulate(monkeypatch)
        response = client.post(
            "/api/ask", json={"question": SETUP}, headers={"Authorization": "Bearer bad key"}
        )
        assert response.status_code == 400
        assert "bad key" not in response.text
        generate.assert_not_awaited()


class TestFailures:
    @pytest.mark.parametrize("question", INVALID)
    def test_bad_input(self, client, question):
        response = client.post("/api/ask", json={"question": question})
        assert response.status_code == 422
        assert "2000" in response.json()["detail"]

    def test_catalog_offline(self, client, settings):
        settings.catalog_db.unlink()
        assert client.get("/api/health").status_code == 503
        assert client.post("/api/ask", json={"question": SETUP}).status_code == 503
        assert not settings.catalog_db.exists()

    def test_missing_document_mount(self, client, settings):
        (settings.documents / "manuals/EX100.md").unlink()
        assert client.get("/api/health").status_code == 503
        assert client.post("/api/ask", json={"question": SETUP}).status_code == 503

    def test_chat_store_offline(self, client, settings, monkeypatch):
        settings.chat_db.write_bytes(b"not a valid database")
        generate = simulate(monkeypatch)
        assert client.get("/api/sessions").status_code == 503
        assert ask(client, SETUP)[-1]["code"] == "database"
        generate.assert_not_awaited()

    def test_missing_key(self, client, settings):
        settings.api_key = ""
        response = client.post("/api/ask", json={"question": SETUP})
        assert response.status_code == 503
        assert "GEMINI_API_KEY" in response.json()["detail"]

    def test_excessive_wait_returns_error(self, client, settings, monkeypatch, caplog):
        async def slow(*args, **kwargs):
            await asyncio.sleep(15)

        settings.timeout = 0.2
        monkeypatch.setattr(AsyncModels, "generate_content", slow)
        events = ask(client, SETUP)
        assert events[-1]["code"] == "timeout"
        assert not any(e["type"] == "answer" for e in events)
        calls = json.loads(
            next(r.message for r in caplog.records if '"error": "timeout"' in r.message)
        )["calls"]
        assert len(calls) == 1 and calls[0]["name"] == "gemini"
        assert calls[0]["ms"] > 0 and calls[0]["state"] in {"running", "cancelled"}

    def test_missing_document_is_logged_as_failed(self, client, monkeypatch, caplog):
        simulate(monkeypatch, tool("read_file", path="manuals/missing.md"), reply("not_found"))
        assert ask(client, SETUP)[-1]["code"] == "search"
        record = next(r.message for r in caplog.records if '"error": "search"' in r.message)
        read = next(c for c in json.loads(record)["calls"] if c["name"] == "read_file")
        assert read["state"] == "failed"

    def test_repeated_search_is_visible_in_failure_log(self, client, settings, monkeypatch, caplog):
        settings.tool_limit = 2
        simulate(monkeypatch, *[tool("search_content", query="HDMI") for _ in range(5)])
        assert ask(client, SETUP)[-1]["code"] == "budget"
        record = next(r.message for r in caplog.records if '"error": "budget"' in r.message)
        names = [call["name"] for call in json.loads(record)["calls"]]
        assert names.count("search_content") == 2
        assert names.count("gemini") == 3
        assert SETUP not in record and "HDMI" not in record

    @pytest.mark.parametrize("code", ["rate_limited", "unavailable", "search", "invalid_citation"])
    def test_failures_never_look_like_answers(self, client, monkeypatch, code):
        async def failure(*args):
            raise agent.AgentError(code)

        monkeypatch.setattr(agent, "ask", failure)
        final = ask(client, SETUP)[-1]
        assert final["type"] == "error" and final["code"] == code
        assert final["message"]

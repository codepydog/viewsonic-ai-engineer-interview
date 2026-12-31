import asyncio
import json
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from google.genai.models import AsyncModels

from backend.agent import agent
from backend.app.main import create_app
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

    def test_excessive_wait_returns_error(self, client, settings, monkeypatch):
        async def slow(*args, **kwargs):
            await asyncio.sleep(15)

        settings.timeout = 0.2
        monkeypatch.setattr(AsyncModels, "generate_content", slow)
        events = ask(client, SETUP)
        assert events[-1]["code"] == "timeout"
        assert not any(e["type"] == "answer" for e in events)

    @pytest.mark.parametrize("code", ["rate_limited", "unavailable", "search", "invalid_citation"])
    def test_failures_never_look_like_answers(self, client, monkeypatch, code):
        async def failure(*args):
            raise agent.AgentError(code)

        monkeypatch.setattr(agent, "ask", failure)
        final = ask(client, SETUP)[-1]
        assert final["type"] == "error" and final["code"] == code
        assert final["message"]

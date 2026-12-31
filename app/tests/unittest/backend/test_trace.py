import json

import pytest
from google.genai.errors import ClientError

from backend.agent.trace import CallTrace
from tests.fixtures.responses import reply, simulate, tool


def read_trace(response, settings):
    request_id = response.headers["X-Request-ID"]
    path = settings.trace_dir / f"{request_id}.json"
    trace = json.loads(path.read_text(encoding="utf-8"))
    assert trace["request_id"] == request_id
    assert trace["started_at"] <= trace["ended_at"]
    return trace


class TestTrace:
    def test_verified_answer_can_be_traced_back_to_the_original_read(
        self, client, settings, monkeypatch
    ):
        question = "How much power can the EX100 deliver?"
        path = "manuals/EX100.md"
        simulate(
            monkeypatch,
            tool("read_file", path=path),
            reply(
                "answer",
                "The EX100 delivers up to 65 W.",
                [{"path": path, "start_line": 15, "end_line": 15}],
                [path],
            ),
        )
        response = client.post(
            "/api/ask", json={"question": question}, headers={"X-Benchmark-Case": "power"}
        )
        final = json.loads(response.text.splitlines()[-1])
        trace = read_trace(response, settings)
        assert trace["error"] is None
        assert trace["case_id"] == "power" and trace["prompt"] == question
        assert trace["session_id"] == final["session_id"]
        assert trace["answer"]["sources"] == final["sources"]
        assert trace["answer"]["cards"] == final["cards"]
        assert trace["estimated_usd"] > 0
        assert trace["settings"]["tool_limit"] == settings.tool_limit
        calls = trace["calls"]
        assert all(c["started_at"] <= c["ended_at"] and c["ms"] >= 0 for c in calls)
        first, read, last, verify = [
            c for c in calls if c["name"] in {"gemini", "read_file", "verify"}
        ]
        assert first["usage"]["input_tokens"] == 10
        assert question in str(first["input"]) and first["output"]["calls"]
        assert read["args"]["path"] == path and read["start_line"] <= 15 <= read["end_line"]
        assert "65 W" in read["output"] and "65 W" in str(last["input"])
        assert verify["state"] == "completed" and "65 W" in str(verify["output"])

    def test_rate_limit_keeps_completed_work_and_masks_credentials(
        self, client, settings, monkeypatch, caplog
    ):
        simulate(
            monkeypatch,
            tool("search_content", query="HDMI"),
            ClientError(429, {"error": {"message": "Too many requests."}}),
        )
        prompt = f'HDMI? {settings.api_key} tab-demo-key password="two words"'
        response = client.post(
            "/api/ask", json={"question": prompt}, headers={"Authorization": "Bearer tab-demo-key"}
        )
        trace = read_trace(response, settings)
        assert trace["error"] == "rate_limited" and trace["answer"] is None
        search = next(c for c in trace["calls"] if c["name"] == "search_content")
        assert search["matches_found"] >= search["returned"] == 1
        assert search["args"]["query"] == "HDMI"
        assert trace["metrics"]["model_calls"] == 2
        assert trace["estimated_usd"] > 0
        assert trace["calls"][-1]["state"] == "failed"
        for secret in [settings.api_key, "tab-demo-key", "two words"]:
            assert secret not in str(trace) and secret not in caplog.text

    @pytest.mark.parametrize("question,code", [("", "invalid_input"), ("Help?", "http_503")])
    def test_early_rejection(self, client, settings, question, code):
        settings.api_key = ""
        response = client.post("/api/ask", json={"question": question})
        trace = read_trace(response, settings)
        assert trace["error"] == code and trace["estimated_usd"] is None

    def test_secret_fields_and_thought_signatures_are_not_retained(self, settings):
        trace = CallTrace("Ask about HDMI")
        with trace.measure("gemini") as call:
            call["output"] = {
                "thought_signature": "private",
                "nested": [{"access_token": "private", "content": "Bearer private"}],
                "text": "GEMINI_API_KEY=private",
                "args": json.dumps({"query": 'HDMI password="two words"'}),
                "draft": json.dumps({"content": 'JSON {"password":"fixture-value"}'}),
                "pages": json.dumps([json.dumps({"password": "private", "path": "guide.md"})]),
            }
        trace.save(settings)
        raw = next(settings.trace_dir.glob("*.json")).read_text(encoding="utf-8")
        for secret in ["private", "thought_signature", "two", "words", "fixture-value"]:
            assert secret not in raw
        output = json.loads(raw)["calls"][0]["output"]
        assert "HDMI" in json.loads(output["args"])["query"]
        assert "JSON" in json.loads(output["draft"])["content"]
        assert json.loads(json.loads(output["pages"])[0])["path"] == "guide.md"

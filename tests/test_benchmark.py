import json
import os

import pytest

from backend.config import Settings
from benchmarks.evaluate import HERE, live, matches
from tests.fixtures.responses import reply, simulate, tool


class TestBenchmark:
    def test_check_rejects_swapped_model_specs(self):
        case = json.loads((HERE / "questions.json").read_text(encoding="utf-8"))[2]
        assert matches(case["expect"], "VG2456: 45 watts. VG2456a: 90 watts.")
        assert not matches(case["expect"], "VG2456: 90 watts. VG2456a: 45 watts.")

    @pytest.mark.live
    @pytest.mark.skipif(os.getenv("RUN_LIVE") != "1", reason="Set RUN_LIVE=1 to call Gemini")
    def test_live_first_question(self, tmp_path):
        settings = Settings(catalog_db=tmp_path / "catalog.db", chat_db=tmp_path / "chat.db")
        assert settings.api_key, "Set GEMINI_API_KEY for the live test"
        cases = json.loads((HERE / "questions.json").read_text(encoding="utf-8"))
        [turn] = live(cases[:1], settings)
        assert turn.get("expected_text") and turn.get("expected_evidence"), turn

    def test_matching_answer_with_irrelevant_passage_fails_evidence_check(
        self, settings, monkeypatch
    ):
        simulate(
            monkeypatch,
            tool("read_file", path="manuals/EX100.md"),
            reply(
                "answer",
                "Select HDMI.",
                [{"path": "manuals/EX100.md", "start_line": 13, "end_line": 13}],
            ),
        )
        case = {
            "question": "Which input should I select for HDMI?",
            "expect": "HDMI",
            "evidence": [{"url": "https://manuals.viewsonic.com/example", "pattern": "HDMI"}],
        }
        [row] = live([case], settings)
        assert row["expected_text"]
        assert not row["expected_evidence"]
        assert row["metrics"]["tool_calls"] == 1

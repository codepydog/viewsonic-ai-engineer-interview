import json
import os

import pytest

from backend.config import Settings
from benchmarks.evaluate import DEFAULT_QUESTIONS, live


class TestLiveGemini:
    @pytest.mark.live
    @pytest.mark.skipif(os.getenv("RUN_LIVE") != "1", reason="Set RUN_LIVE=1 to call Gemini")
    def test_live_first_question(self, tmp_path):
        settings = Settings(catalog_db=tmp_path / "catalog.db", chat_db=tmp_path / "chat.db")
        assert settings.api_key, "Set GEMINI_API_KEY for the live test"
        cases = json.loads(DEFAULT_QUESTIONS.read_text(encoding="utf-8"))
        [turn] = live(cases[:1], settings)
        assert turn.get("expected_text") and turn.get("expected_evidence"), turn

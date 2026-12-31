import json

from benchmarks.evaluate import DEFAULT_QUESTIONS, live, matches, prompt_cache_summary
from tests.fixtures.responses import reply, simulate, tool


class TestBenchmark:
    def test_cache_rate_includes_reported_usage_from_failed_attempts(self):
        failed = {"error": "rate_limited", "metrics": {"input_tokens": 100, "cached_tokens": 80}}
        retry = {"prior_attempts": [failed], "metrics": {"input_tokens": 300, "cached_tokens": 20}}
        missing = {"error": "timeout"}
        assert prompt_cache_summary([retry, missing]) == {
            "input_tokens": 400,
            "cached_tokens": 100,
            "prompt_cache_hit_rate_pct": 25.0,
        }
        assert prompt_cache_summary([missing])["prompt_cache_hit_rate_pct"] is None

    def test_model_clarification_checks_the_request_and_not_just_the_word_model(self):
        case = json.loads(DEFAULT_QUESTIONS.read_text(encoding="utf-8"))[3]
        for question in (
            "Which ViewSonic model are you using?",
            "What is the exact model of your monitor?",
            "Could you please specify the exact model of your monitor so I can provide "
            "the preset resolution?",
        ):
            assert matches(case["expect"], question)
        for text in (
            "This model has a resolution of 1920 x 1080.",
            "Which input are you using on this model?",
            "What resolution does your model support?",
            "Could you share your screen size?",
        ):
            assert not matches(case["expect"], text)

    def test_check_rejects_swapped_model_specs(self):
        case = json.loads(DEFAULT_QUESTIONS.read_text(encoding="utf-8"))[2]
        assert matches(case["expect"], "VG2456: 45 watts. VG2456a: 90 watts.")
        assert not matches(case["expect"], "VG2456: 90 watts. VG2456a: 45 watts.")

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

    def test_recommendation_checks_citations_without_assuming_a_correct_answer(
        self, settings, monkeypatch
    ):
        simulate(
            monkeypatch,
            tool("read_file", path="manuals/EX100.md"),
            reply(
                "answer",
                "The EX100 supplies 65 W.",
                [{"path": "manuals/EX100.md", "start_line": 15, "end_line": 15}],
            ),
        )
        case = {"question": "Which monitor can charge my laptop?", "review": "Check power."}
        [row] = live([case], settings)
        assert row["passages_match"]
        assert row["review"] == case["review"]
        assert "expected_text" not in row

    def test_manual_follow_up_marks_missing_context_until_next_chat(self, settings, monkeypatch):
        from google.genai.errors import ServerError

        simulate(
            monkeypatch,
            reply("clarify_question"),
            ServerError(503, {"error": {"message": "unavailable"}}),
            reply("clarify_model"),
            reply("clarify_question"),
        )
        cases = [
            {"question": question, "review": "Check constraints", "follow_up": follow_up}
            for question, follow_up in [
                ("I want a gaming monitor", False),
                ("27 inches", True),
                ("And 65 W charging", True),
                ("I need a menu display", False),
            ]
        ]
        first, failed, continued, fresh = live(cases, settings)
        assert "answer" in first and "error" in failed
        assert "history_warning" in continued and "answer" in continued
        assert "history_warning" not in fresh and "answer" in fresh

    def test_retry_waits_and_keeps_failure_trace(self, settings, monkeypatch):
        from google.genai.errors import ClientError

        waits = []
        monkeypatch.setattr("benchmarks.evaluate.sleep", waits.append)
        simulate(
            monkeypatch,
            ClientError(429, {"error": {"message": "Please retry in 71.2s."}}),
            reply("clarify_model"),
        )
        [turn] = live(
            [{"question": "Which cable do I need?", "review": "Ask a question."}],
            settings,
            retry_rate_limit=True,
        )
        [previous] = turn["prior_attempts"]
        assert waits == [72.2]
        assert previous["error"] == "rate_limited" and "answer" in turn
        for row in (previous, turn):
            trace = json.loads(
                (settings.trace_dir / (row["request_id"] + ".json")).read_text(encoding="utf-8")
            )
            assert trace["case_id"] == "discovery-01"

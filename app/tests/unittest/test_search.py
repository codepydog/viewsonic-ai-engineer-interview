import asyncio
import json

import pytest

from backend.agent.agent import AgentError, ask
from backend.agent.search import DocumentSearch
from backend.database import model_paths
from tests.fixtures.responses import reply, simulate, tool


class TestWorkspace:
    def test_exact_model_hint_does_not_match_a_similar_variant(self, settings):
        assert model_paths(settings, "Which input on ex100?") == ["manuals/EX100.md"]
        assert model_paths(settings, "EX100-4K or EX100A?") == []

    def test_caps_case_insensitive_search_results(self, settings, monkeypatch):
        for index in reversed(range(15)):
            (settings.documents / f"manuals/{index}.md").write_text("HDMI", encoding="utf-8")
        generate = simulate(
            monkeypatch, tool("search_content", query="hdmi", limit=50), reply("clarify_model")
        )
        asyncio.run(ask("Which HDMI port?", "a", "user", settings, lambda _: None))
        last = generate.await_args.kwargs["contents"][-1].parts[0].function_response
        result = json.loads(last.response["result"])
        assert result["matches_found"] == 16 and result["truncated"]
        hits = result["files"]
        assert [hit["file"] for hit in hits] == sorted(f"manuals/{i}.md" for i in range(15))[:10]

    def test_reading_large_document_requires_explicit_ranges(self, settings, monkeypatch):
        manual = settings.documents / "manuals/long.md"
        manual.write_text("line text\n" * 60000 + "Special feature", encoding="utf-8")
        generate = simulate(
            monkeypatch,
            tool("list_files", pattern="*.md", recursive=True),
            tool("search_content", query="Special feature"),
            tool("read_file", path="manuals/long.md", start_line=1, end_line=60001),
            tool("read_file", path="manuals/long.md", start_line=60001, end_line=60001),
            reply("not_found"),
        )
        asyncio.run(ask("Is that feature available?", "a", "user", settings, lambda _: None))
        contents = generate.await_args_list[-1].kwargs["contents"]
        results = [
            part.function_response.response["result"]
            for content in contents
            for part in content.parts
            if part.function_response
        ]
        assert "manuals/long.md" in results[0]
        assert json.loads(results[1])["files"] == [
            {"file": "manuals/long.md", "line": 60001, "snippet": "Special feature"}
        ]
        assert len(results[2].splitlines()) == 120
        assert "Special feature" in results[3]

    def test_literal_search_stays_inside_documents(self, settings):
        search = DocumentSearch(settings.documents)
        (settings.documents / "INDEX.md").write_text("--help", encoding="utf-8")
        (settings.documents / "manuals/options.md").write_text("--help", encoding="utf-8")
        assert search.search_content("private", "..").startswith("Error")
        assert json.loads(search.search_content(".*"))["files"] == []
        hits = json.loads(search.search_content("--help"))["files"]
        assert [hit["file"] for hit in hits] == ["manuals/options.md"]

    def test_missing_grep_is_a_search_error(self, settings, monkeypatch):
        monkeypatch.setenv("PATH", "")
        simulate(monkeypatch, tool("search_content", query="HDMI"), reply("not_found"))
        with pytest.raises(AgentError) as error:
            asyncio.run(ask("Which input?", "a", "user", settings, lambda _: None))
        assert error.value.code == "search"

    def test_cannot_read_outside_documents(self, settings, monkeypatch):
        (settings.documents.parent / "private.md").write_text("Private data", encoding="utf-8")
        generate = simulate(
            monkeypatch, tool("read_file", path="../private.md"), reply("not_found")
        )
        with pytest.raises(AgentError) as exc:
            asyncio.run(ask("Show private data.", "a", "user", settings, lambda _: None))
        assert exc.value.code == "search"
        assert "Private data" not in str(generate.await_args_list[-1].kwargs["contents"])

    def test_budget_stops_repeated_search(self, settings, monkeypatch):
        settings.tool_limit = 2
        generate = simulate(monkeypatch, *[tool("search_content", query="HDMI") for _ in range(6)])
        with pytest.raises(AgentError) as exc:
            asyncio.run(ask("Search forever.", "a", "user", settings, lambda _: None))
        assert exc.value.code == "budget"
        assert generate.await_count <= 3

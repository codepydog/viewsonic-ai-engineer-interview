import asyncio
import json

import pytest

from backend.agent.agent import AgentError, ask
from backend.agent.search import MAX_RESULT, DocumentSearch
from backend.database import model_paths
from tests.fixtures.responses import reply, simulate, tool


class TestDocumentSearch:
    def test_exact_model_hint_does_not_match_a_similar_variant(self, settings):
        assert model_paths(settings, "Which input on ex100?") == ["manuals/EX100.md"]
        assert model_paths(settings, "EX100-4K or EX100A?") == []

    def test_pages_case_insensitive_search_results(self, settings, monkeypatch):
        for index in reversed(range(15)):
            (settings.documents / f"manuals/{index}.md").write_text("HDMI", encoding="utf-8")
        generate = simulate(
            monkeypatch, tool("search_content", query="hdmi", limit=10), reply("clarify_model")
        )
        asyncio.run(ask("Which HDMI port?", "a", "user", settings, lambda _: None))
        last = generate.await_args.kwargs["contents"][-1].parts[0].function_response
        result = json.loads(last.response["result"])
        assert result["matches_found"] == 16 and result["truncated"]
        search = DocumentSearch(settings.documents)
        rest = json.loads(search.search_content("hdmi", offset=result["next_offset"]))
        assert rest["next_offset"] is None and rest["returned"] == 6
        hits = result["files"] + rest["files"]
        assert [hit["file"] for hit in hits] == sorted(f"manuals/{i}.md" for i in range(15)) + [
            "manuals/EX100.md"
        ]
        assert json.loads(search.search_content("hdmi", limit=50))["files"] == hits

    def test_narrows_candidates_then_reads_original_evidence(self, settings):
        search = DocumentSearch(settings.documents)
        guide = json.loads(search.list_files())["files"][0]
        assert guide == {
            "path": "manuals/EX100.md",
            "title": "EX100 User Guide",
            "summary": "Setup and power for the EX100.",
        }
        (settings.documents / "manuals/other.md").write_text("HDMI\nUSB-C", encoding="utf-8")
        paths = json.loads(search.search_content("hdmi", require=["65 w"], output_mode="files"))
        assert paths["files"] == [guide["path"]]
        hits = json.loads(search.search_content("usb-c", files=paths["files"], context_lines=1))
        assert hits["matches_found"] == 1
        hit = hits["files"][0]
        assert "2560 x 1440" in hit["context"]["14"]
        assert search.read_file(hit["file"], start_line=hit["line"], line_count=1) == (
            "15: | USB-C power delivery | 65 W |"
        )

    def test_pages_long_results_without_skipping_lines(self, settings):
        search = DocumentSearch(settings.documents)
        name = "manuals/long.md"
        long_line = "a" * (MAX_RESULT + 100) + "needle"
        (settings.documents / name).write_text(
            (("needle" + "x" * 320 + "\n") * 80) + long_line, encoding="utf-8"
        )
        first = json.loads(search.search_content("needle", limit=100))
        assert first["matches_found"] == 81 and first["next_offset"] == first["returned"]
        rest = json.loads(search.search_content("needle", offset=first["next_offset"], limit=100))
        assert [hit["line"] for hit in first["files"] + rest["files"]] == list(range(1, 82))
        assert "needle" in rest["files"][-1]["snippet"]
        part, offset = search.read_file(name, start_line=81).split(" [next_char_offset=")
        tail = search.read_file(name, start_line=81, char_offset=int(offset[:-1]))
        assert part.removeprefix("81: ") + tail.removeprefix("81: ") == long_line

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
        assert search.search_content("private", files=["../private.md"]).startswith("Error")
        assert search.list_files("..").startswith("Error")
        assert search.read_file("INDEX.md").startswith("Error")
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

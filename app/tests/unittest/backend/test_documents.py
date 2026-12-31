from pathlib import Path

import pytest

from backend.config import Settings
from backend.database import count_documents, get_source
from scripts.ingest import ingest
from tests.fixtures.archive import ARTICLE, ARTICLE_METADATA
from tests.fixtures.documents import GUIDE


class TestDocumentUpdates:
    def test_import_html_and_rebuild_without_touching_chat(
        self, settings: Settings, tmp_path: Path
    ) -> None:
        archive = tmp_path / "archive"
        (archive / "faqs").mkdir(parents=True)
        (archive / "faqs/input.html").write_text(ARTICLE, encoding="utf-8")
        (archive / "faqs/input.yaml").write_text(ARTICLE_METADATA, encoding="utf-8")
        settings.chat_db.write_bytes(b"existing conversation")
        root = settings.documents
        ingest(root, settings.catalog_db, archive)
        assert count_documents(settings) == 2
        text = (root / "faqs/input.md").read_text(encoding="utf-8")
        assert "Menu" not in text
        assert "## Input selection" in text
        assert "1. Select the connected port." in text
        assert "| HDMI | HDMI 1 |" in text
        assert "[Read more](https://example.org/guide)" in text
        line = text.splitlines().index("| HDMI | HDMI 1 |") + 1
        source = get_source(settings, "faqs/input.md", line, line)
        assert source["passage"] == "| HDMI | HDMI 1 |"
        assert source["url"] == "https://example.org/faq"
        index = (root / "INDEX.md").read_text(encoding="utf-8")
        assert "[Signal troubleshooting](faqs/input.md)" in index
        assert "Input selection" in index

        ingest(root, settings.catalog_db, archive)
        assert (root / "INDEX.md").read_text(encoding="utf-8") == index
        assert count_documents(settings) == 2
        assert settings.chat_db.read_bytes() == b"existing conversation"

    def test_reject_duplicate_before_updating_collection(
        self, settings: Settings, tmp_path: Path
    ) -> None:
        archive = tmp_path / "archive"
        (archive / "manuals").mkdir(parents=True)
        (archive / "manuals/duplicate.md").write_text(GUIDE, encoding="utf-8")
        with pytest.raises(ValueError, match="Duplicate"):
            ingest(settings.documents, settings.catalog_db, archive)
        assert not (settings.documents / "manuals/duplicate.md").exists()
        assert count_documents(settings) == 1

    def test_outdated_citation_fails_until_reindex(self, settings: Settings) -> None:
        path = "manuals/EX100.md"
        updated = GUIDE.replace("HDMI", "DisplayPort")
        line = next(i for i, text in enumerate(updated.splitlines(), 1) if "DisplayPort" in text)
        (settings.documents / path).write_text(updated, encoding="utf-8")
        with pytest.raises(OSError, match="changed"):
            get_source(settings, path, line, line)
        ingest(settings.documents, settings.catalog_db)
        assert "DisplayPort" in get_source(settings, path, line, line)["passage"]

import os
from pathlib import Path

import pytest

from backend.config import Settings
from backend.database import build_catalog
from tests.fixtures.documents import GUIDE

os.environ["AGNO_TELEMETRY"] = "false"


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    docs = tmp_path / "documents"
    (docs / "manuals").mkdir(parents=True)
    (docs / "manuals/EX100.md").write_text(GUIDE, encoding="utf-8")
    cfg = Settings(
        documents=docs,
        trace_dir=tmp_path / "traces",
        chat_db=tmp_path / "chat.db",
        catalog_db=tmp_path / "documents.db",
        api_key="test-key",
    )
    build_catalog(docs, cfg.catalog_db)
    return cfg


@pytest.fixture
def client(settings):
    from fastapi.testclient import TestClient

    from backend.api.main import create_app

    with TestClient(create_app(settings)) as test_client:
        yield test_client

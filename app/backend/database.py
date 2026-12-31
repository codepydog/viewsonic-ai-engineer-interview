import json
import re
import sqlite3
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import yaml

from backend.config import Settings


def document_paths(root: Path) -> list[Path]:
    paths = []
    for p in root.rglob("*"):
        if p.is_symlink() or not p.resolve().is_relative_to(root.resolve()):
            raise ValueError(f"Unexpected document link: {p}")
        if p.is_dir() or p == root / "INDEX.md":
            continue
        if p.suffix != ".md" or not p.is_file():
            raise ValueError(f"Only Markdown files belong in the document collection: {p}")
        paths.append(p)
    return sorted(paths)


def _parse(text: str, path: Path) -> dict[str, Any]:
    header, boundary, body = text.removeprefix("---\n").partition("\n---\n")
    if not text.startswith("---\n") or not boundary:
        raise ValueError(f"Missing YAML front matter in {path}")
    meta = yaml.safe_load(header)
    title, _, content = body.lstrip().partition("\n")
    if not isinstance(meta, dict) or not title.startswith("# ") or not content.strip():
        raise ValueError(f"Missing metadata, title or content in {path}")
    url = urlparse(str(meta.get("source_url", "")))
    if url.scheme != "https" or not url.hostname or url.username:
        raise ValueError(f"Invalid source URL in {path}")
    if not isinstance(meta.get("models"), list) or not all(
        isinstance(m, str) and m.strip() for m in meta["models"]
    ):
        raise ValueError(f"Expected a list of product models in {path}")
    return {**meta, "title": title[2:].strip()}


def read_metadata(file: Path) -> dict[str, Any]:
    return _parse(file.read_text(encoding="utf-8"), file)


def build_catalog(root: Path, db: Path) -> int:
    rows = []
    for file in document_paths(root):
        text = file.read_text(encoding="utf-8")
        meta = _parse(text, file)
        path = file.relative_to(root).as_posix()
        rows.append(
            (
                path,
                file.parent.name,
                meta["title"],
                meta["source_url"],
                json.dumps(meta["models"]),
                json.dumps(meta, default=str),
                sha256(text.encode()).digest(),
            )
        )
    if not rows:
        raise ValueError(f"No documents found in {root}")
    db.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("DROP TABLE IF EXISTS documents")
        conn.execute("""CREATE TABLE documents (
            path TEXT PRIMARY KEY, category TEXT, title TEXT, source_url TEXT,
            models TEXT, metadata TEXT, digest BLOB
        )""")
        conn.executemany("INSERT INTO documents VALUES (?, ?, ?, ?, ?, ?, ?)", rows)
    return len(rows)


def _connect(db: Path) -> sqlite3.Connection:
    return sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True, timeout=1)


def count_documents(settings: Settings) -> int:
    with closing(_connect(settings.catalog_db)) as conn:
        count, sample = conn.execute("SELECT COUNT(*), MIN(path) FROM documents").fetchone()
    if sample and not (settings.documents / sample).is_file():
        raise OSError("The document collection has changed. Rebuild the catalog.")
    return int(count)


def model_paths(settings: Settings, question: str) -> list[str]:
    words = re.findall(r"[A-Z0-9]+(?:[-.][A-Z0-9]+)*", question.upper())
    candidates = [word for word in words if any(c.isdigit() for c in word)]
    if not candidates:
        return []
    with closing(_connect(settings.catalog_db)) as conn:
        rows = conn.execute(
            """SELECT DISTINCT d.path FROM documents d, json_each(d.models) m
               WHERE upper(m.value) IN (SELECT value FROM json_each(?))
               ORDER BY d.path LIMIT 5""",
            (json.dumps(candidates),),
        )
        return [row[0] for row in rows]


def get_source(settings: Settings, path: str, start_line: int, end_line: int) -> dict[str, str]:
    with closing(_connect(settings.catalog_db)) as conn:
        row = conn.execute(
            "SELECT title, source_url, digest FROM documents WHERE path = ?", (path,)
        ).fetchone()
    if not row:
        raise ValueError("Unknown document")
    file = (settings.documents / path).resolve()
    if not file.is_relative_to(settings.documents.resolve()):
        raise ValueError("Invalid document path")
    text = file.read_text(encoding="utf-8")
    if sha256(text.encode()).digest() != row[2]:
        raise OSError("Document changed since indexing")
    lines = text.split("\n")
    header_end = lines.index("---", 1) + 1
    if not header_end < start_line <= end_line <= len(lines) or end_line - start_line >= 30:
        raise ValueError("Invalid citation range")
    passage = "\n".join(lines[start_line - 1 : end_line]).strip()
    if (
        not passage
        or len(passage) > 3000
        or all(not line.strip() or line.startswith("#") for line in passage.splitlines())
    ):
        raise ValueError("Expected a short passage from the document body")
    return {"title": row[0], "url": row[1], "passage": passage, "path": path}

"""Prepare authorized local documents and rebuild their index and SQLite catalog."""

import argparse
from collections import Counter
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import quote, urljoin

import yaml

from backend.config import ROOT
from backend.database import build_catalog, document_paths, read_metadata


def convert_html(path: Path) -> str:
    from bs4 import BeautifulSoup
    from markdownify import markdownify

    sidecar = path.with_suffix(".yaml")
    if sidecar.is_symlink():
        raise ValueError(f"Unexpected symlink: {sidecar}")
    metadata = yaml.safe_load(sidecar.read_text(encoding="utf-8"))
    if not isinstance(metadata, dict) or not metadata.get("source_url"):
        raise ValueError(f"{sidecar}: expected YAML metadata including source_url")
    page = BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")
    selector = metadata.pop("selector", "article, main, .mw-parser-output")
    content = page.select_one(selector)
    if not content:
        raise ValueError(f"{path}: no content matching {selector!r}")
    for element in content.select("nav, script, style, noscript, .mw-editsection"):
        element.decompose()
    for link in content.select("a[href]"):
        link["href"] = urljoin(metadata["source_url"], str(link["href"]))
    for image in content.select("img"):
        image.replace_with(str(image.get("alt", "")))
    body = markdownify(str(content), heading_style="ATX", bullets="-").strip()
    title = metadata.pop("title", "")
    if title and not body.startswith(f"# {title}\n"):
        body = f"# {title}\n\n{body}"
    header = yaml.safe_dump(metadata, sort_keys=False, allow_unicode=True)
    return f"---\n{header}---\n\n{body}\n"


def prepare(source: Path, staging: Path) -> None:
    if not source.is_dir():
        raise ValueError(f"Missing archive directory: {source}")
    for path in sorted(source.glob("*/*")):
        if path.suffix not in {".html", ".md"}:
            continue
        if path.is_symlink() or path.parent.is_symlink():
            raise ValueError(f"Unexpected symlink: {path}")
        target = staging / path.parent.name / path.with_suffix(".md").name
        target.parent.mkdir(exist_ok=True)
        text = convert_html(path) if path.suffix == ".html" else path.read_text(encoding="utf-8")
        with target.open("x", encoding="utf-8", newline="\n") as output:
            output.write(text)
    if not any(staging.glob("*/*.md")):
        raise ValueError(f"No category/*.md or category/*.html documents in {source}")


def cell(text: str) -> str:
    return " ".join(text.split()).replace("|", r"\|").replace("[", r"\[").replace("]", r"\]")


def render_index(files: dict[Path, Path]) -> str:
    rows = [
        "# Document index",
        "",
        f"{len(files)} documents. Open the local file for the original passage.",
        "",
        "| Title | Category | Models | Summary | Official source |",
        "| --- | --- | --- | --- | --- |",
    ]
    seen: dict[str, Path] = {}
    for relative, file in sorted(files.items(), key=lambda pair: pair[0].as_posix()):
        meta = read_metadata(file)
        url = meta["source_url"]
        if not meta["title"] or not meta.get("language") or "region" not in meta:
            raise ValueError(f"{relative}: expected title, language and region")
        date.fromisoformat(str(meta.get("retrieved_at"))[:10])
        if meta.get("updated_at"):
            date.fromisoformat(str(meta["updated_at"])[:10])
        body = file.read_text(encoding="utf-8").split("\n---\n", 1)[1]
        for key in (url, " ".join(body.split())):
            if key in seen:
                raise ValueError(f"Duplicate source or text: {relative} and {seen[key]}")
            seen[key] = relative
        local = quote(relative.as_posix())
        models = ", ".join(meta["models"]) or "General"
        headings = [line[3:] for line in body.splitlines() if line.startswith("## ")]
        summary = meta.get("summary") or ", ".join(headings[:4])
        if not isinstance(summary, str) or not summary.strip():
            raise ValueError(f"{relative}: add a summary or section heading")
        rows.append(
            f"| [{cell(meta['title'])}]({local}) | {relative.parent.name} | {cell(models)} "
            f"| {cell(summary)} | [Source](<{url}>) |"
        )
    return "\n".join(rows) + "\n"


def ingest(root: Path, db: Path, source: Path | None = None, *, check: bool = False) -> None:
    index = root / "INDEX.md"
    if index.is_symlink():
        raise ValueError(f"Unexpected symlink: {index}")
    files = {p.relative_to(root): p for p in document_paths(root)} if root.exists() else {}
    with TemporaryDirectory() as temp:
        staging = Path(temp)
        if source:
            prepare(source, staging)
            files.update({p.relative_to(staging): p for p in document_paths(staging)})
        if not files:
            raise ValueError(f"No documents in {root}")
        rendered = render_index(files)
        sizes = [file.stat().st_size for file in files.values()]
        print(f"{len(files)} documents, {sum(sizes)} bytes, largest {max(sizes)} bytes")
        for category, count in sorted(Counter(path.parent.name for path in files).items()):
            print(f"{category}: {count}")
        for path, size in zip(files, sizes, strict=True):
            if size > 500 * 1024:
                print(f"Warning: {path} exceeds Agno's 500 KiB content search limit")
        if check:
            if index.read_text(encoding="utf-8") != rendered:
                raise ValueError(f"Stale index: {index}")
            return
        for relative, file in files.items():
            if file.is_relative_to(staging):
                target = root / relative
                if not target.resolve().is_relative_to(root.resolve()):
                    raise ValueError(f"Unexpected destination: {target}")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(file.read_bytes())
        index.write_text(rendered, encoding="utf-8", newline="\n")
    build_catalog(root, db)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--documents", type=Path, default=ROOT / "documents")
    parser.add_argument("--db", type=Path, default=ROOT / "data/documents.db")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--import-from", type=Path, help="Merge a local Markdown or HTML archive")
    modes.add_argument("--check", action="store_true", help="Validate documents and index only")
    args = parser.parse_args()
    try:
        ingest(args.documents, args.db, args.import_from, check=args.check)
    except (OSError, ValueError, yaml.YAMLError) as error:
        parser.error(str(error))

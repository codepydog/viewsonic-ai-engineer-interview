import json
import subprocess
from collections.abc import Iterator
from itertools import islice
from pathlib import Path, PureWindowsPath
from typing import Any, Literal

import yaml

from backend.database import document_paths, read_metadata

MAX_RESULT = 16_000


def _page(items: Iterator[Any], offset: int, limit: int) -> str:
    if offset < 0 or limit <= 0:
        return "Error: use a nonnegative offset and positive limit"
    rows: list[Any] = []
    room = MAX_RESULT - 256
    total = 0
    for total, item in enumerate(items, 1):
        if total <= offset or len(rows) >= limit or room <= 0:
            continue
        room -= len(json.dumps(item, ensure_ascii=False)) + 2
        if room >= 0:
            rows.append(item)
    end = offset + len(rows)
    if end < total and not rows:
        return "Error: result too large, narrow the query"
    return json.dumps(
        {
            "matches_found": total,
            "returned": len(rows),
            "offset": offset,
            "next_offset": end if end < total else None,
            "truncated": end < total,
            "files": rows,
        },
        ensure_ascii=False,
    )


class DocumentSearch:
    def __init__(self, root: Path):
        self.root = root.resolve()

    def _path(self, name: str) -> Path:
        path = Path(name)
        if PureWindowsPath(name).anchor or ".." in path.parts or ":" in name:
            raise ValueError
        target = self.root / path
        if target.resolve() != target or not target.is_relative_to(self.root):
            raise ValueError
        return target

    def _document(self, name: str) -> Path:
        path = self._path(name)
        if path.suffix != ".md" or path == self.root / "INDEX.md" or not path.is_file():
            raise ValueError
        return path

    def list_files(
        self,
        directory: str = ".",
        pattern: str = "*.md",
        recursive: bool = True,
        offset: int = 0,
        limit: int = 20,
    ) -> str:
        """List titles, paths and summaries. Use next_offset for the next page.

        :param directory: Relative directory within the collection.
        :param pattern: Filename glob.
        :param recursive: Include nested folders.
        :param offset: Number of results to skip.
        :param limit: Maximum results requested.
        """
        try:
            folder = self._path(directory)
            if not folder.is_dir():
                raise ValueError

            def summaries() -> Iterator[dict[str, str]]:
                paths = (
                    p
                    for p in document_paths(self.root)
                    if p.is_relative_to(folder)
                    and (recursive or p.parent == folder)
                    and p.match(pattern)
                )
                for i, path in enumerate(paths):
                    meta = {}
                    if offset <= i < offset + limit:
                        try:
                            meta = read_metadata(path)
                        except ValueError, yaml.YAMLError:
                            pass
                    yield {
                        "path": path.relative_to(self.root).as_posix(),
                        "title": str(meta.get("title", path.stem))[:256],
                        "summary": str(meta.get("summary", ""))[:512],
                    }

            return _page(summaries(), offset, limit)
        except OSError, ValueError:
            return "Error: invalid document directory or pattern"

    def search_content(
        self,
        query: str,
        directory: str = ".",
        limit: int = 20,
        offset: int = 0,
        output_mode: Literal["files", "matches"] = "matches",
        context_lines: int = 0,
        files: list[str] | None = None,
        require: list[str] | None = None,
    ) -> str:
        """Find a literal phrase ignoring case. Filter by other phrases anywhere in each file.

        :param query: One phrase to locate, for example a field name. No regex.
        :param directory: Relative folder within the collection.
        :param limit: Maximum results requested.
        :param offset: Pass next_offset to continue the same search.
        :param output_mode: files returns unique paths, matches returns numbered matching lines.
        :param context_lines: Up to 3 lines before and after each match.
        :param files: Restrict to these root-relative candidate paths.
        :param require: Additional literal phrases that must ALL occur in the same document.
        """
        if not query.strip() or any(c in query for c in "\r\n\0"):
            return "Error: provide a single search phrase"
        if output_mode not in {"files", "matches"} or not 0 <= context_lines <= 3:
            return "Error: use files or matches and 0 to 3 context lines"
        try:
            folder = self._path(directory)
            if not folder.is_dir():
                raise ValueError
            candidates = {self._document(f) for f in files} if files is not None else None
            # Send the literal pattern over stdin. Only grep's NUL-separated paths enter memory.
            result = subprocess.run(
                ["grep", "-rFilZ", "--include=*.md", "--file=-", "."],
                input=query,
                cwd=folder,
                capture_output=True,
                timeout=5,
                encoding="utf-8",
            )
            if result.returncode not in (0, 1):
                return "Error: document search failed"
            paths = sorted(folder / name for name in result.stdout.split("\0") if name)
            terms = [term.casefold() for term in require or []]

            def hits() -> Iterator[str | dict[str, Any]]:
                for path in paths:
                    if path == self.root / "INDEX.md" or (
                        candidates is not None and path not in candidates
                    ):
                        continue
                    name = path.relative_to(self.root).as_posix()
                    text = self._document(name).read_text(encoding="utf-8")
                    folded = text.casefold()
                    if not all(term in folded for term in terms):
                        continue
                    if output_mode == "files":
                        yield name
                        continue
                    lines = text.split("\n")
                    for i, line in enumerate(lines):
                        position = line.casefold().find(query.casefold())
                        if position < 0:
                            continue
                        start = max(0, position - min(80, max(0, 320 - len(query))))
                        hit: dict[str, Any] = {
                            "file": name,
                            "line": i + 1,
                            "snippet": line[start : start + 320],
                        }
                        if context_lines:
                            hit["context"] = {
                                j + 1: lines[j][:320]
                                for j in range(
                                    max(0, i - context_lines),
                                    min(len(lines), i + context_lines + 1),
                                )
                                if j != i
                            }
                        yield hit

            return _page(hits(), offset, limit)
        except OSError, ValueError, subprocess.TimeoutExpired:
            return "Error: document search unavailable or invalid path"

    def read_file(
        self,
        path: str,
        start_line: int = 1,
        line_count: int = 120,
        end_line: int | None = None,
        encoding: str = "utf-8",
        char_offset: int = 0,
    ) -> str:
        """Read numbered original lines. Continue with the line after the last returned.

        :param path: Root-relative Markdown path.
        :param start_line: First line, numbered from 1.
        :param line_count: Number of lines requested, up to 120 per call.
        :param end_line: Optional inclusive last line.
        :param encoding: UTF-8 only.
        :param char_offset: For an oversized line, resume on the same line at next_char_offset.
        """
        if start_line < 1 or line_count < 1 or char_offset < 0 or encoding.lower() != "utf-8":
            return "Error: invalid line range, offset or encoding"
        stop = start_line + min(line_count, 120) - 1
        if end_line is not None:
            stop = min(stop, end_line)
        if stop < start_line:
            return "Error: end_line precedes start_line"
        rows: list[str] = []
        room = MAX_RESULT
        try:
            with self._document(path).open(encoding="utf-8") as stream:
                for n, raw in enumerate(islice(stream, start_line - 1, stop), start_line):
                    line = raw.rstrip("\n")
                    if n == start_line:
                        if char_offset > len(line):
                            return "Error: offset beyond end of line"
                        line = line[char_offset:]
                    row = f"{n}: {line}"
                    if len(row) > room:
                        if not rows:
                            return (
                                row[:15900]
                                + f" [next_char_offset={char_offset + 15900 - len(str(n)) - 2}]"
                            )
                        break
                    room -= len(row) + 1
                    rows.append(row)
        except OSError, ValueError, OverflowError:
            return "Error: unable to read this document"
        return "\n".join(rows) or "Error: start_line beyond end of document"

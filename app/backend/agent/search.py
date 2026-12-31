import json
import subprocess
from pathlib import Path


class DocumentSearch:
    def __init__(self, root: Path):
        self.root = root.resolve()

    def search_content(self, query: str, directory: str = ".", limit: int = 10) -> str:
        """Find literal text ignoring case. Return the first matching line per Markdown file.

        :param query: Model number or short phrase.
        :param directory: Relative folder inside the document collection.
        :param limit: Maximum matching files to return, up to ten.
        """
        if not query.strip() or any(c in query for c in "\r\n\0"):
            return "Error: provide a single search phrase"
        try:
            folder = (self.root / directory).resolve()
            if not folder.is_relative_to(self.root) or not folder.is_dir():
                return "Error: invalid document directory"
            # NUL separates filenames from line numbers, even when a name contains a colon.
            command = [
                "grep",
                "--recursive",
                "--fixed-strings",
                "--ignore-case",
                "--include=*.md",
                "--exclude=INDEX.md",
                "--with-filename",
                "--null",
                "--line-number",
                "--max-count=1",
                "--file=-",
                ".",
            ]
            # Pass the literal pattern through stdin to avoid wildcard expansion on Windows.
            result = subprocess.run(
                command, input=query, cwd=folder, capture_output=True, timeout=5, encoding="utf-8"
            )
        except OSError, ValueError, subprocess.TimeoutExpired:
            return "Error: document search unavailable"
        if result.returncode not in (0, 1):
            return "Error: document search failed"
        files: list[dict[str, str | int]] = []
        matches = sorted(result.stdout.rstrip("\n").split("\n")) if result.stdout else []
        for match in matches[: max(1, min(limit, 10))]:
            name, separator, line = match.partition("\0")
            if not separator:
                return "Error: invalid search result"
            number, snippet = line.split(":", 1)
            path = (folder / name).relative_to(self.root).as_posix()
            files.append({"file": path, "line": int(number), "snippet": snippet[:320]})
        return json.dumps(
            {
                "query": query,
                "matches_found": len(matches),
                "truncated": len(matches) > len(files),
                "files": files,
            }
        )

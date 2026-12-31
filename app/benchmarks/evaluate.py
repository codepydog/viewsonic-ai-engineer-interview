"""Run local search probes or explicitly opt in to paid Gemini requests."""

import argparse
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter, sleep
from typing import Any

from backend.agent.search import DocumentSearch
from backend.config import Settings
from backend.database import document_paths, read_metadata

Row = dict[str, Any]
DEFAULT_QUESTIONS = Path(__file__).resolve().parent / "cases" / "displays.json"


def matches(pattern: str, text: str) -> bool:
    return re.search(pattern, text, re.IGNORECASE | re.DOTALL) is not None


def probe(search: DocumentSearch, evidence: Row, paths: dict[str, str]) -> Row:
    start = perf_counter()
    result = search.search_content(query=evidence["query"])
    if result.startswith("Error"):
        raise RuntimeError(f"{result}. Check that GNU grep is installed.")
    hits = json.loads(result)["files"]
    elapsed = (perf_counter() - start) * 1000
    path = paths.get(evidence["url"])
    rank = next((i for i, hit in enumerate(hits, 1) if hit["file"] == path), None)
    return {"query": evidence["query"], "path": path, "rank": rank, "search_ms": elapsed}


def check_sources(evidence: list[Row], sources: list[Row], root: Path) -> bool:
    if bool(evidence) != bool(sources):
        return False
    for source in sources:
        file = (root / source["path"]).resolve()
        if not file.is_relative_to(root.resolve()) or not file.is_file():
            return False
        if source["url"] != read_metadata(file)["source_url"]:
            return False
        if not source["passage"] or source["passage"] not in file.read_text(encoding="utf-8"):
            return False
    return all(
        any(
            source["url"] == item["url"] and matches(item["pattern"], source["passage"])
            for source in sources
        )
        for item in evidence
    )


def cost_usd(metrics: dict[str, float], model: str) -> float | None:
    # Standard text rates on 2026-12-31 at https://ai.google.dev/gemini-api/docs/pricing
    rates = {"gemini-helium": (1.50, 0.075, 7.50), "gemini-3.5-flash-lite": (0.30, 0.03, 2.50)}
    if model not in rates or not metrics.get("input_tokens") or "output_tokens" not in metrics:
        return None
    input_price, cache_price, output_price = rates[model]
    cached = metrics.get("cached_tokens", 0)
    fresh = metrics["input_tokens"] - cached
    return (
        input_price * fresh + cache_price * cached + output_price * metrics["output_tokens"]
    ) / 1_000_000


def live(cases: list[Row], settings: Settings, pause: float = 0) -> list[Row]:
    from fastapi.testclient import TestClient

    from backend.api.main import create_app

    rows: list[Row] = []
    with TestClient(create_app(settings)) as client:
        session = None
        for case in cases:
            question = case["question"]
            if case.get("follow_up") and session is None:
                rows.append({"question": question, "error": "Previous turn failed"})
                continue
            payload = {
                "question": question,
                "session_id": session if case.get("follow_up") else None,
            }
            if rows and pause:
                sleep(pause)
            start = perf_counter()
            response = client.post("/api/ask", json=payload)
            elapsed = (perf_counter() - start) * 1000
            event = json.loads(response.text.splitlines()[-1])
            row = {"question": question, "client_ms": elapsed}
            rows.append(row)
            session = event.get("session_id")
            if event.get("type") != "answer":
                row["error"] = event.get("code") or event.get("detail") or response.status_code
                if row["error"] == "rate_limited":
                    break
                continue
            row.update(
                answer=event["content"],
                sources=event["sources"],
                expected_text=matches(case["expect"], event["content"]),
                expected_evidence=check_sources(
                    case["evidence"], event["sources"], settings.documents
                ),
                metrics=event["metrics"],
                estimated_usd=cost_usd(event["metrics"], settings.model),
            )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--questions", type=Path, default=DEFAULT_QUESTIONS)
    parser.add_argument("--documents", type=Path, default=Settings().documents)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--pause", type=float, default=0, help="Seconds between live questions")
    parser.add_argument(
        "--live", action="store_true", help="Send questions and documents to Gemini"
    )
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be positive.")
    if args.pause < 0:
        parser.error("--pause must be nonnegative.")
    cases = json.loads(args.questions.read_text(encoding="utf-8"))[: args.limit]
    root = args.documents.resolve()
    paths = {
        read_metadata(f)["source_url"]: f.relative_to(root).as_posix() for f in document_paths(root)
    }
    if not paths or not cases:
        parser.error("Provide a nonempty collection and question set.")
    evidence = [item for case in cases for item in case["evidence"]]
    report: Row = {"documents": len(paths), "questions": args.questions.name}
    if args.live:
        if not Settings().api_key:
            parser.error("Set GEMINI_API_KEY to run live questions.")
        for item in evidence:
            if item["url"] not in paths:
                parser.error(f"Missing expected source: {item['url']}")
        with TemporaryDirectory() as temp:
            cfg = Settings(
                documents=root, catalog_db=Path(temp) / "docs.db", chat_db=Path(temp) / "chat.db"
            )
            rows = live(cases, cfg, args.pause)
        passed = sum(bool(r.get("expected_text") and r.get("expected_evidence")) for r in rows)
        report.update(
            mode="live", model=cfg.model, planned=len(cases), checks_passed=passed, turns=rows
        )
        grounded = sum(
            bool(r.get("sources") and r["expected_text"] and r["expected_evidence"]) for r in rows
        )
        if grounded and all(r.get("estimated_usd") is not None for r in rows):
            report["estimated_usd_per_grounded_pass"] = (
                sum(r["estimated_usd"] for r in rows) / grounded
            )
    else:
        search = DocumentSearch(root)
        probes = [probe(search, item, paths) for item in evidence]
        report.update(
            mode="offline", probes=probes, hits=sum(p["rank"] is not None for p in probes)
        )
    result = json.dumps(report, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(result + "\n", encoding="utf-8")
    print(result)


if __name__ == "__main__":
    main()

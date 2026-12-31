"""Run local search probes or explicitly opt in to paid Gemini requests."""

import argparse
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter, sleep
from typing import Any

from backend.agent.search import DocumentSearch
from backend.agent.trace import cost_usd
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
    if not passages_match(sources, root):
        return False
    return all(
        any(
            source["url"] == item["url"] and matches(item["pattern"], source["passage"])
            for source in sources
        )
        for item in evidence
    )


def passages_match(sources: list[Row], root: Path) -> bool:
    for source in sources:
        file = (root / source["path"]).resolve()
        if not file.is_relative_to(root.resolve()) or not file.is_file():
            return False
        if source["url"] != read_metadata(file)["source_url"]:
            return False
        if not source["passage"] or source["passage"] not in file.read_text(encoding="utf-8"):
            return False
    return True


def prompt_cache_summary(rows: list[Row]) -> Row:
    inputs = cached = 0
    for row in rows:
        for attempt in [*row.get("prior_attempts", []), row]:
            metrics = attempt.get("metrics", {})
            inputs += int(metrics.get("input_tokens", 0))
            cached += int(metrics.get("cached_tokens", 0))
    return {
        "input_tokens": inputs,
        "cached_tokens": cached,
        "prompt_cache_hit_rate_pct": round(100 * cached / inputs, 2) if inputs else None,
    }


def live(
    cases: list[Row], settings: Settings, pause: float = 0, retry_rate_limit: bool = False
) -> list[Row]:
    from fastapi.testclient import TestClient

    from backend.api.main import create_app

    rows: list[Row] = []
    with TestClient(create_app(settings)) as client:
        session = None
        incomplete = False
        for number, case in enumerate(cases, 1):
            question = case["question"]
            manual = "review" in case
            if not case.get("follow_up"):
                session = None
                incomplete = False
            elif session is None and not manual:
                rows.append({"question": question, "error": "Previous turn failed"})
                continue
            elif session is None:
                incomplete = True
            payload = {"question": question, "session_id": session}
            if rows and pause:
                sleep(pause)
            case_id = f"{'discovery' if manual else 'support'}-{number:02d}"
            attempts = []
            for attempt in range(2):
                start = perf_counter()
                response = client.post(
                    "/api/ask", json=payload, headers={"X-Benchmark-Case": case_id}
                )
                elapsed = (perf_counter() - start) * 1000
                event = json.loads(response.text.splitlines()[-1])
                request_id = response.headers["x-request-id"]
                row: Row = {
                    "case_id": case_id,
                    "request_id": request_id,
                    "question": question,
                    "client_ms": elapsed,
                }
                if event.get("type") == "answer":
                    break
                # A failed turn can still have metered calls before the error.
                trace = settings.trace_dir / f"{request_id}.json"
                record = json.loads(trace.read_text(encoding="utf-8")) if trace.exists() else {}
                row["metrics"] = record.get("metrics", {})
                if event.get("code") != "rate_limited" or not retry_rate_limit or attempt:
                    break
                calls = record.get("calls", [])
                wait = max(
                    61.0, max((call.get("retry_after_s", 0) for call in calls), default=0) + 1
                )
                attempts.append({**row, "error": "rate_limited", "wait_s": wait})
                sleep(wait)
            if attempts:
                row["prior_attempts"] = attempts
            rows.append(row)
            if manual:
                row["review"] = case["review"]
                if incomplete:
                    row["history_warning"] = "Incomplete conversation. Review separately."
            if event.get("type") != "answer":
                incomplete = True
                if not manual:
                    session = None
                row["error"] = event.get("code") or event.get("detail") or response.status_code
                if row["error"] == "rate_limited" and not retry_rate_limit:
                    break
                continue
            session = event["session_id"]
            row.update(
                answer=event["content"],
                cards=event.get("cards", []),
                sources=event["sources"],
                metrics=event["metrics"],
                estimated_usd=cost_usd(event["metrics"], settings.model),
            )
            if manual:
                if row["sources"]:
                    row["passages_match"] = passages_match(row["sources"], settings.documents)
            else:
                row["expected_text"] = matches(case["expect"], event["content"])
                row["expected_evidence"] = check_sources(
                    case["evidence"], event["sources"], settings.documents
                )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--questions", type=Path, default=DEFAULT_QUESTIONS)
    parser.add_argument("--documents", type=Path, default=Settings().documents)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--limit", type=int)
    parser.add_argument(
        "--retry-rate-limit",
        action="store_true",
        help="Retry a rate-limited turn once after at least one minute",
    )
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
    manual = all("review" in case for case in cases)
    if not manual and any("review" in case for case in cases):
        parser.error("Keep manual and automatically scored questions in separate files.")
    if manual and not args.live:
        parser.error("Recommendation questions require --live and manual review.")
    evidence = [item for case in cases for item in case.get("evidence", [])]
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
            rows = live(cases, cfg, args.pause, args.retry_rate_limit)
        report.update(mode="live", model=cfg.model, planned=len(cases), turns=rows)
        report.update(prompt_cache_summary(rows))
        if manual:
            report["scoring"] = "manual"
        else:
            report["checks_passed"] = sum(
                bool(r.get("expected_text") and r.get("expected_evidence")) for r in rows
            )
            grounded = sum(
                bool(r.get("sources") and r["expected_text"] and r["expected_evidence"])
                for r in rows
            )
            if grounded and all(
                r.get("estimated_usd") is not None and not r.get("prior_attempts") for r in rows
            ):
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

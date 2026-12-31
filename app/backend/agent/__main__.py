import argparse
import asyncio
import sqlite3
from uuid import uuid4

from backend.agent.agent import AgentError, ask
from backend.agent.trace import CallTrace
from backend.config import Settings
from backend.database import build_catalog, count_documents


def main() -> None:
    parser = argparse.ArgumentParser(description="Ask a question using the local documents.")
    parser.add_argument("question")
    options = parser.parse_args()
    settings = Settings()
    trace = CallTrace(options.question, str(uuid4()))
    try:
        if settings.catalog_db.exists():
            count_documents(settings)
        else:
            build_catalog(settings.documents, settings.catalog_db)
        answer = asyncio.run(ask(options.question, trace.session_id, "cli", settings, print, trace))
    except (AgentError, OSError, sqlite3.Error, ValueError) as exc:
        trace.save(settings, error=exc.code if isinstance(exc, AgentError) else "database")
        parser.exit(1, f"{exc}\n")
    trace.save(settings, answer=answer)
    print(answer.model_dump_json(indent=2))


if __name__ == "__main__":
    main()

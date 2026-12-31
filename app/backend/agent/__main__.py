import argparse
import asyncio
from uuid import uuid4

from backend.agent.agent import AgentError, ask
from backend.config import Settings
from backend.database import build_catalog


def main() -> None:
    parser = argparse.ArgumentParser(description="Ask a question using the local documents.")
    parser.add_argument("question")
    options = parser.parse_args()
    settings = Settings()
    try:
        if not settings.catalog_db.exists():
            build_catalog(settings.documents, settings.catalog_db)
        answer = asyncio.run(ask(options.question, str(uuid4()), "cli", settings, print))
    except (AgentError, OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
    print(answer.model_dump_json(indent=2))


if __name__ == "__main__":
    main()

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

APP_DIR = Path(__file__).resolve().parents[1]
ROOT = APP_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT / ".env", extra="ignore", populate_by_name=True, env_prefix="QA_"
    )

    api_key: str = Field("", validation_alias="GEMINI_API_KEY", repr=False)
    model: str = Field("gemini-3.5-flash-lite", validation_alias="GEMINI_MODEL")
    documents: Path = ROOT / "documents"
    catalog_db: Path = ROOT / "data/documents.db"
    chat_db: Path = ROOT / "data/chat.db"
    timeout: float = Field(30, gt=0)
    tool_limit: int = Field(10, gt=0)
    context_budget: int = Field(800_000, ge=1)
    trace_dir: Path = ROOT / "local/traces"

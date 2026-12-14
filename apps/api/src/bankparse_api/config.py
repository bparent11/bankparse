import os
from functools import lru_cache
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]


class Settings:
    def __init__(self) -> None:
        self.data_dir = Path(os.environ.get("BANKPARSE_DATA_DIR", REPO_ROOT / "data")).resolve()
        self.database_url = os.environ.get("BANKPARSE_DATABASE_URL", f"sqlite:///{self.data_dir / 'bankparse.db'}")
        self.uploads_dir = self.data_dir / "uploads"
        self.max_upload_mb = int(os.environ.get("BANKPARSE_MAX_UPLOAD_MB", "20"))
        # Local LLM used to categorize operations. Only a local Ollama server is supported on purpose.
        self.ollama_url = os.environ.get("BANKPARSE_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
        self.ollama_model = os.environ.get("BANKPARSE_OLLAMA_MODEL", "gemma4:latest")  # suggested for precise runs
        self.ollama_fast_model = os.environ.get("BANKPARSE_OLLAMA_FAST_MODEL", "gemma4:e2b")  # suggested for fast runs
        # Desktop app (see desktop.py): the web pages exported to static files, served by the API itself.
        web_dir = os.environ.get("BANKPARSE_WEB_DIR")
        self.web_dir = Path(web_dir).resolve() if web_dir else None
        self.desktop = os.environ.get("BANKPARSE_DESKTOP") == "1"
        settings_file = os.environ.get("BANKPARSE_SETTINGS_FILE")  # desktop: where the chosen data folder is kept
        self.settings_file = Path(settings_file) if settings_file else None


@lru_cache
def get_settings() -> Settings:
    return Settings()

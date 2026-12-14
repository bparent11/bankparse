"""About the app itself: version, data folder (desktop app), and the web pages when the API serves them."""

import json
from pathlib import Path

from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from bankparse_api import __version__
from bankparse_api.config import get_settings

router = APIRouter(prefix="/api/app", tags=["app"])


class AppInfo(BaseModel):
    version: str
    desktop: bool  # running as the desktop app (the data folder can be changed)
    data_dir: str
    next_data_dir: str | None  # chosen folder, used from the next start (desktop app)


class DataDirIn(BaseModel):
    path: str = Field(min_length=1, max_length=500)


def read_desktop_settings(path: Path | None) -> dict:
    if path is None or not path.is_file():
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


@router.get("/info", response_model=AppInfo)
def app_info() -> AppInfo:
    settings = get_settings()
    chosen = read_desktop_settings(settings.settings_file).get("data_dir")
    current = str(settings.data_dir)
    return AppInfo(
        version=__version__,
        desktop=settings.desktop,
        data_dir=current,
        next_data_dir=chosen if chosen and Path(chosen).resolve() != settings.data_dir else None,
    )


@router.put("/data-dir", response_model=AppInfo)
def set_data_dir(body: DataDirIn) -> AppInfo:
    """Desktop app: the folder holding the database and the PDFs, used from the next start. A folder that already
    holds a bankparse database (``bankparse.db``) reuses it; otherwise a new, empty one is created there."""
    settings = get_settings()
    if not settings.desktop or settings.settings_file is None:
        raise HTTPException(400, "Le dossier des données se change seulement dans l'application de bureau.")
    path = Path(body.path.strip()).expanduser()
    if not path.is_absolute():
        raise HTTPException(422, "Indiquez un chemin complet (ex : D:\\Documents\\Bankparse).")
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".bankparse-write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except OSError as e:
        raise HTTPException(400, f"Dossier inutilisable : {e}") from None
    stored = read_desktop_settings(settings.settings_file)
    stored["data_dir"] = str(path.resolve())
    settings.settings_file.parent.mkdir(parents=True, exist_ok=True)
    settings.settings_file.write_text(json.dumps(stored, indent=2, ensure_ascii=False), encoding="utf-8")
    return app_info()


def serve_web_pages(app: FastAPI, web_dir: Path) -> None:
    """Serve the static export of the web app (``next build`` with BANKPARSE_TARGET=desktop): ``/previsions``
    is ``previsions.html``, assets are files. Registered last, so the API routes match first."""
    root = web_dir.resolve()

    @app.get("/{path:path}", include_in_schema=False)
    def web_page(path: str) -> FileResponse:
        if path.startswith("api/"):
            raise HTTPException(404, "Not Found")
        target = (root / path).resolve()
        if not target.is_relative_to(root):  # "../" in the path
            raise HTTPException(404, "Not Found")
        for candidate in (target, target.with_name(target.name + ".html"), target / "index.html"):
            if candidate.is_file():
                return FileResponse(candidate)
        return FileResponse(root / "404.html", status_code=404)

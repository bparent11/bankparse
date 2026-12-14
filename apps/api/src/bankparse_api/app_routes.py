"""About the app itself: version, data folder, and the web pages when the API serves them (desktop app)."""

from pathlib import Path

from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from bankparse_api import __version__
from bankparse_api.config import get_settings

router = APIRouter(prefix="/api/app", tags=["app"])


class AppInfo(BaseModel):
    version: str
    desktop: bool  # running as the desktop app (data always in %LOCALAPPDATA%\Bankparse)
    data_dir: str


@router.get("/info", response_model=AppInfo)
def app_info() -> AppInfo:
    settings = get_settings()
    return AppInfo(version=__version__, desktop=settings.desktop, data_dir=str(settings.data_dir))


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

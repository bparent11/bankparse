"""Desktop app: the API serves the exported web pages, and the data folder can be chosen for the next start."""

import json

from bankparse_api import __version__
from bankparse_api.app_routes import serve_web_pages
from bankparse_api.config import get_settings
from fastapi import FastAPI
from fastapi.testclient import TestClient


def test_web_pages_are_served_after_the_api(tmp_path):
    web = tmp_path / "out"
    (web / "_next").mkdir(parents=True)
    (web / "index.html").write_text("home")
    (web / "previsions.html").write_text("forecast")
    (web / "404.html").write_text("missing")
    (web / "_next" / "app.js").write_text("js")
    (tmp_path / "secret.txt").write_text("private")

    app = FastAPI()

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    serve_web_pages(app, web)
    client = TestClient(app)
    assert client.get("/").text == "home"
    assert client.get("/previsions").text == "forecast"
    assert client.get("/_next/app.js").text == "js"
    assert client.get("/api/health").json() == {"status": "ok"}
    missing = client.get("/nope")
    assert (missing.status_code, missing.text) == (404, "missing")
    assert client.get("/api/nope").status_code == 404 and client.get("/api/nope").json()
    assert client.get("/..%2fsecret.txt").status_code == 404


def test_app_info_and_data_folder(client, tmp_path, monkeypatch):
    info = client.get("/api/app/info").json()
    assert (info["version"], info["desktop"], info["next_data_dir"]) == (__version__, False, None)
    # Outside the desktop app, the folder comes from BANKPARSE_DATA_DIR only.
    assert client.put("/api/app/data-dir", json={"path": str(tmp_path / "x")}).status_code == 400

    settings_file = tmp_path / "settings" / "settings.json"
    monkeypatch.setattr(get_settings(), "desktop", True)
    monkeypatch.setattr(get_settings(), "settings_file", settings_file)
    assert client.put("/api/app/data-dir", json={"path": "relative/folder"}).status_code == 422
    chosen = tmp_path / "Mes données"
    r = client.put("/api/app/data-dir", json={"path": str(chosen)})
    assert r.status_code == 200 and r.json()["next_data_dir"] == str(chosen.resolve())
    assert chosen.is_dir() and list(chosen.iterdir()) == []  # writable, and the test file was removed
    assert json.loads(settings_file.read_text(encoding="utf-8")) == {"data_dir": str(chosen.resolve())}


def test_window_bridge_exposes_no_object_to_the_page():
    """pywebview walks every public attribute of js_api: a window object there froze the whole app."""
    from bankparse_api.desktop import JsApi

    bridge = JsApi()
    bridge._window = object()
    assert [name for name in vars(bridge) if not name.startswith("_")] == []

"""Desktop app: the API serves the exported web pages, and the data folder can be chosen for the next start."""

from bankparse_api import __version__
from bankparse_api.app_routes import serve_web_pages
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


def test_app_info(client, tmp_path):
    info = client.get("/api/app/info").json()
    assert info == {"version": __version__, "desktop": False, "data_dir": str(tmp_path.resolve())}
    # The data folder cannot be changed from the app (the desktop app always uses %LOCALAPPDATA%\\Bankparse).
    assert client.put("/api/app/data-dir", json={"path": str(tmp_path / "x")}).status_code == 404


def test_desktop_data_folder_is_always_in_appdata(monkeypatch, tmp_path):
    from bankparse_api import desktop

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("BANKPARSE_DATA_DIR", str(tmp_path / "elsewhere"))
    monkeypatch.setattr(desktop, "FROZEN", True)  # the installed app ignores BANKPARSE_DATA_DIR
    assert desktop.data_dir() == tmp_path / "Bankparse"

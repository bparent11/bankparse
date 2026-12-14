"""Desktop app: the API and the web pages in one program, shown in its own window (pywebview, Edge WebView2).

- Data: ``%LOCALAPPDATA%\\Bankparse`` by default, or the folder chosen in the app (Réglages), kept in
  ``%LOCALAPPDATA%\\Bankparse\\settings.json``. BANKPARSE_DATA_DIR still wins (development).
- The server listens on 127.0.0.1 only, on a free port; it stops when the window is closed.
- One instance at a time per data folder (a second one would run a second categorization on the same base).

Run from the sources (after ``npm run build:desktop`` in apps/web):
    uv run --group desktop python -m bankparse_api.desktop
The installer is built by packaging/desktop/build.py.
"""

from __future__ import annotations

import json
import os
import socket
import sys
import threading
import time
from pathlib import Path

APP_NAME = "Bankparse"


def app_home() -> Path:
    """Where the app keeps its settings (and its data by default)."""
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / APP_NAME


FROZEN = getattr(sys, "frozen", False)  # running from the PyInstaller bundle
# Always the same port when possible: the pages keep their preferences (theme, user, accounts) per origin.
PREFERRED_PORT = 47613


def web_dir() -> Path:
    """The web pages exported to static files: in the bundle, or apps/web/out when run from the sources."""
    if FROZEN:
        return Path(sys._MEIPASS) / "web"
    return Path(__file__).resolve().parents[4] / "apps" / "web" / "out"


def data_dir(settings_file: Path) -> Path:
    if os.environ.get("BANKPARSE_DATA_DIR"):
        return Path(os.environ["BANKPARSE_DATA_DIR"])
    try:
        chosen = json.loads(settings_file.read_text(encoding="utf-8")).get("data_dir")
    except (OSError, ValueError, AttributeError):
        chosen = None
    return Path(chosen) if chosen else app_home()


def choose_port() -> int:
    for port in (PREFERRED_PORT, 0):  # 0: any free port (the pages then start with default preferences)
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", port))
            except OSError:
                continue
            return s.getsockname()[1]
    raise RuntimeError("no free port")


def message_box(text: str) -> None:
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, text, APP_NAME, 0x40)  # MB_ICONINFORMATION
    else:
        print(text, file=sys.stderr)


def single_instance(folder: Path):
    """An exclusive lock on a file of the data folder, held while the app runs (None: already running)."""
    folder.mkdir(parents=True, exist_ok=True)
    handle = open(folder / ".bankparse.lock", "a+")  # noqa: SIM115  (kept open on purpose)
    try:
        if sys.platform == "win32":
            import msvcrt

            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return None
    return handle


class JsApi:
    """Functions the web pages can call (``window.pywebview.api``).

    pywebview exposes every public attribute to the page, walking into objects: the window must stay private
    (leading underscore), otherwise it walks the .NET window object endlessly and the whole app freezes.
    """

    def __init__(self) -> None:
        self._window = None

    def choose_folder(self) -> str | None:
        import webview

        result = self._window.create_file_dialog(webview.FileDialog.FOLDER) if self._window else None
        return result[0] if result else None


def main() -> None:
    if FROZEN:  # no console: keep messages in a log file (uvicorn and logging need a stream)
        app_home().mkdir(parents=True, exist_ok=True)
        log = open(app_home() / "bankparse.log", "w", encoding="utf-8", buffering=1)  # noqa: SIM115
        sys.stdout = sys.stderr = log
    settings_file = app_home() / "settings.json"
    folder = data_dir(settings_file)
    lock = single_instance(folder)
    if lock is None:
        message_box(f"{APP_NAME} est déjà ouvert.")
        return

    os.environ["BANKPARSE_DATA_DIR"] = str(folder)
    os.environ["BANKPARSE_DESKTOP"] = "1"
    os.environ["BANKPARSE_SETTINGS_FILE"] = str(settings_file)
    os.environ.setdefault("BANKPARSE_WEB_DIR", str(web_dir()))

    import uvicorn
    import webview

    from bankparse_api import __version__
    from bankparse_api.main import app

    port = choose_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", log_config=None))
    thread = threading.Thread(target=server.run, name="api", daemon=True)
    thread.start()
    deadline = time.monotonic() + 60
    while not server.started:
        if not thread.is_alive() or time.monotonic() > deadline:
            message_box(f"{APP_NAME} n'a pas pu démarrer (dossier des données : {folder}).")
            return
        time.sleep(0.05)

    print(f"{APP_NAME} {__version__}: http://127.0.0.1:{port}/ (data: {folder})", flush=True)
    if os.environ.get("BANKPARSE_NO_WINDOW") == "1":  # tests of the bundle: serve until the process is stopped
        thread.join()
        return

    js_api = JsApi()
    js_api._window = webview.create_window(
        APP_NAME, f"http://127.0.0.1:{port}/", js_api=js_api, width=1320, height=880, min_size=(900, 600)
    )
    # The pages keep their own preferences (theme, chosen user and accounts) in the WebView's storage.
    webview.start(private_mode=False, storage_path=str(app_home() / "webview"))

    server.should_exit = True
    thread.join(timeout=10)
    lock.close()


if __name__ == "__main__":
    main()

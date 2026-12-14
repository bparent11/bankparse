"""Build the Windows desktop app and its installer.

    uv run --group desktop python packaging/desktop/build.py [--skip-web] [--no-installer]

1. the web pages exported to static files (apps/web: npm run build:desktop -> apps/web/out);
2. the program folder (PyInstaller): packaging/desktop/dist/Bankparse/Bankparse.exe;
3. the installer (Inno Setup, if installed): packaging/desktop/dist/Bankparse-Setup-<version>.exe.

The version is bankparse_api.__version__ (apps/api/src/bankparse_api/__init__.py).
"""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
DIST = HERE / "dist"
BUILD = HERE / "build"

sys.path.insert(0, str(REPO / "apps" / "api" / "src"))
from bankparse_api import __version__


def run(cmd: list[str], cwd: Path) -> None:
    print(f"\n> {' '.join(cmd)}  ({cwd})", flush=True)
    subprocess.run(cmd, cwd=cwd, check=True, shell=sys.platform == "win32" and cmd[0] == "npm")


def version_resource() -> None:
    """Windows file properties of Bankparse.exe (version shown in Explorer)."""
    numbers = (__version__.split("+")[0].split("-")[0].split(".") + ["0"] * 4)[:4]
    v = tuple(int(n) if n.isdigit() else 0 for n in numbers)
    BUILD.mkdir(parents=True, exist_ok=True)
    (BUILD / "version-info.txt").write_text(
        f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={v}, prodvers={v}),
  kids=[StringFileInfo([StringTable('040C04B0', [
    StringStruct('CompanyName', 'bankparse'),
    StringStruct('FileDescription', 'Bankparse'),
    StringStruct('FileVersion', '{__version__}'),
    StringStruct('ProductName', 'Bankparse'),
    StringStruct('ProductVersion', '{__version__}'),
    StringStruct('OriginalFilename', 'Bankparse.exe')])]),
    VarFileInfo([VarStruct('Translation', [1036, 1200])])]
)
""",
        encoding="utf-8",
    )


def find_iscc() -> Path | None:
    found = shutil.which("iscc")
    if found:
        return Path(found)
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
        for sub in ("Inno Setup 6", r"Programs\Inno Setup 6"):
            candidate = Path(base or "") / sub / "ISCC.exe"
            if base and candidate.is_file():
                return candidate
    return None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-web", action="store_true", help="reuse apps/web/out")
    parser.add_argument("--no-installer", action="store_true", help="stop after the program folder")
    args = parser.parse_args()
    print(f"Bankparse {__version__}")

    if not args.skip_web:
        run(["npm", "run", "build:desktop"], REPO / "apps" / "web")
    if not (REPO / "apps" / "web" / "out" / "index.html").is_file():
        sys.exit("apps/web/out is missing: run without --skip-web")

    version_resource()
    run(
        [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
         "--distpath", str(DIST), "--workpath", str(BUILD / "pyinstaller"), str(HERE / "bankparse.spec")],
        HERE,
    )
    print(f"\nProgram folder: {DIST / 'Bankparse'}")

    if args.no_installer:
        return
    iscc = find_iscc()
    if iscc is None:
        print("\nInno Setup not found: no installer built. Install it (winget install JRSoftware.InnoSetup) and rerun.")
        return
    run(
        [str(iscc), f"/DAppVersion={__version__}", f"/DSourceDir={DIST / 'Bankparse'}", f"/DOutputDir={DIST}",
         f"/DIconFile={HERE / 'bankparse.ico'}", str(HERE / "installer.iss")],
        HERE,
    )
    print(f"\nInstaller: {DIST / f'Bankparse-Setup-{__version__}.exe'}")


if __name__ == "__main__":
    main()

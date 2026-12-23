"""Makes `dist/Shubibinman.exe`, which needs no Python: py tools/build_windows.py

It packs the Python this runs with, its pygame and the committed files of the port, and compiles a small starter around them
with the C# compiler that is part of Windows. No ROM and nothing made from one goes in.
"""
from __future__ import annotations

import hashlib
import io
import os
import subprocess
import sys
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
COMPILER = Path(os.environ["WINDIR"]) / "Microsoft.NET" / "Framework64" / "v4.0.30319" / "csc.exe"
GAME = ("run.py", "README.md", "pyproject.toml", "src/", "hd/")  # what of the port it needs
NEVER = (".sfc", ".smc", ".bs", ".wav", ".pcm", ".pkl")
UNUSED = {"test", "tests", "idlelib", "tkinter", "turtledemo", "ensurepip", "lib2to3", "site-packages", "__pycache__", "venv", "pydoc_data"}
UNUSED_PARTS = ("_test", "_ctypes_test", "_tkinter", "tcl", "tk8", "xxlimited", "py.ico", "pyc.ico", "pyd.ico")
UNUSED_PYGAME = {"docs", "examples", "tests", "__pycache__", "__pyinstaller"}


def python_files() -> list[tuple[Path, str]]:
    base = Path(sys.base_prefix)
    dll = f"python{sys.version_info.major}{sys.version_info.minor}.dll"
    names = ["pythonw.exe", dll, "python3.dll", "vcruntime140.dll", "vcruntime140_1.dll"]
    found = [(base / name, name) for name in names]
    found.append((base / "LICENSE.txt", "licenses/Python.txt"))
    for folder, unused in (("Lib", UNUSED), ("DLLs", set())):
        for path in sorted((base / folder).rglob("*")):
            inside = path.relative_to(base)
            if path.is_file() and not unused & set(inside.parts) and not path.name.startswith(UNUSED_PARTS):
                found.append((path, inside.as_posix()))
    import pygame

    package = Path(pygame.__file__).parent
    for path in sorted(package.rglob("*")):
        inside = path.relative_to(package)
        if path.is_file() and not UNUSED_PYGAME & set(inside.parts):
            found.append((path, f"packages/pygame/{inside.as_posix()}"))
    for path in sorted(package.parent.glob("pygame-*.dist-info/*")):
        if path.name in ("METADATA", "LICENSE", "LGPL.txt"):
            found.append((path, f"licenses/pygame-{path.name}"))
    return found


def game_files() -> list[tuple[Path, str]]:
    listed = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout.decode().split("\0")
    return [(ROOT / name, f"game/{name}") for name in listed if name and name.startswith(GAME)]


def pack() -> bytes:
    files = python_files() + game_files()
    wrong = [name for _, name in files if name.lower().endswith(NEVER)]
    if wrong:
        raise SystemExit(f"these must not go in: {wrong}")
    whole = io.BytesIO()
    with zipfile.ZipFile(whole, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path, name in files:
            entry = zipfile.ZipInfo(name, (2020, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(entry, path.read_bytes())
        # Only these folders count: no other Python on the computer, nor its settings, can get in the way.
        archive.writestr(f"python{sys.version_info.major}{sys.version_info.minor}._pth", "Lib\nDLLs\npackages\ngame\\src\n")
    return whole.getvalue()


def icon() -> bytes:
    """A gold bolt on blue, drawn here: nothing from the game."""
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    import pygame

    size = 256
    picture = pygame.Surface((size, size), pygame.SRCALPHA)
    pygame.draw.rect(picture, (24, 32, 96), (8, 8, 240, 240), border_radius=48)
    pygame.draw.rect(picture, (120, 200, 255), (8, 8, 240, 240), 10, border_radius=48)
    pygame.draw.polygon(picture, (255, 214, 70), [(150, 32), (62, 142), (118, 142), (98, 224), (196, 106), (136, 106)])
    png = io.BytesIO()
    pygame.image.save(picture, png, "icon.png")
    body = png.getvalue()
    return b"\0\0\1\0\1\0" + b"\0\0\0\0\1\0\x20\0" + len(body).to_bytes(4, "little") + (22).to_bytes(4, "little") + body


def main() -> None:
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    work = DIST / "work"
    work.mkdir(parents=True, exist_ok=True)
    packed = pack()
    (work / "game.zip").write_bytes(packed)
    (work / "game.ico").write_bytes(icon())
    build = f"{version}-{hashlib.sha256(packed).hexdigest()[:10]}"
    code = (ROOT / "tools" / "windows" / "launcher.cs").read_text(encoding="utf-8")
    (work / "launcher.cs").write_text(code.replace("VERSION", version).replace('"BUILD"', f'"{build}"'), encoding="utf-8")
    target = DIST / "Shubibinman.exe"
    subprocess.run([
        str(COMPILER), "/nologo", "/target:winexe", "/platform:x64", "/optimize", f"/out:{target}", f"/win32icon:{work / 'game.ico'}",
        f"/resource:{work / 'game.zip'},game.zip", "/r:System.IO.Compression.dll", "/r:System.IO.Compression.FileSystem.dll",
        str(work / "launcher.cs"),
    ], check=True)
    print(f"{target}: {target.stat().st_size / 1e6:.1f} MB, {build}")


if __name__ == "__main__":
    main()

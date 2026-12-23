from __future__ import annotations

import argparse
import sys
import traceback
from pathlib import Path

from . import rom as rom_module
from .tiles import decode_tile


def write_sheet(data: bytes, offset: int, count: int, bpp: int, out: Path, cols: int = 16) -> None:
    """Draw consecutive tiles in greyscale, for spotting uncompressed graphics."""
    import pygame

    size = bpp * 8
    count = min(count, (len(data) - offset) // size)
    if offset < 0 or count < 1:
        raise ValueError("no complete tiles at that offset")
    sheet = pygame.Surface((cols * 8, -(-count // cols) * 8), depth=8)
    top = (1 << bpp) - 1
    sheet.set_palette([(min(i, top) * 255 // top,) * 3 for i in range(256)])
    for n in range(count):
        tile = pygame.image.frombuffer(decode_tile(data, offset + n * size, bpp), (8, 8), "P")
        tile.set_palette(sheet.get_palette())
        sheet.blit(tile, (n % cols * 8, n // cols * 8))
    out.parent.mkdir(parents=True, exist_ok=True)
    pygame.image.save(sheet, str(out))


def tell(message: str) -> None:
    """The Windows file has no console: it says it in a box."""
    if not rom_module.IN_WINDOWS_FILE:
        print(f"error: {message}", file=sys.stderr)
    elif sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, message, "Shubibinman Zero: Enhanced", 0x10040)  # with an i, in front


def main(argv: list[str] | None = None) -> int:
    try:
        return _main(argv)
    except Exception:
        if not rom_module.IN_WINDOWS_FILE:
            raise
        try:
            (rom_module.HOME / "error.txt").write_text(traceback.format_exc(), encoding="utf-8")
        except OSError:
            pass
        tell("The game stopped because of a mistake in it. What happened is in error.txt, next to the game.")
        return 1


def _main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if stream:  # there is none without a console
            stream.reconfigure(errors="replace")  # the title is Japanese
    parser = argparse.ArgumentParser(prog="shubibinman")
    parser.add_argument("--rom", type=Path, help="ROM path (default: search the project)")
    sub = parser.add_subparsers(dest="command")
    play = sub.add_parser("play", help="play (default), from the title screen")
    parser.add_argument("--window", action="store_true", help="start in a window instead of full screen")
    play.add_argument("level", type=int, choices=range(1, 7), nargs="?", help="skip the opening and title, and start a game at this level")
    sub.add_parser("export", help="save all decoded graphics as PNGs in extracted/")
    sub.add_parser("info", help="identify and verify the ROM")
    sheet = sub.add_parser("tiles", help="save raw ROM data as a tile sheet PNG")
    sheet.add_argument("offset", type=lambda s: int(s, 0), help="file offset, e.g. 0x0A0000")
    sheet.add_argument("--count", type=int, default=1024)
    sheet.add_argument("--cols", type=int, default=16)
    sheet.add_argument("--bpp", type=int, choices=(2, 4, 8), default=4)
    sheet.add_argument("--out", type=Path)
    sub.add_parser("sprites", help="browse the heroes' animation frames")
    sub.add_parser("sounds", help="listen to every song and sample")
    args = parser.parse_args(argv)

    try:
        rom = rom_module.load(args.rom)
        if args.command == "info":
            print(f"Title:    {rom.title}")
            print(f"SHA-1:    {rom.sha1}")
            print(f"Checksum: {rom.computed_checksum:04X} (matches header)")
            known = rom.sha1 == rom_module.KNOWN_SHA1
            print(f"Version:  {'the one this port targets' if known else 'UNKNOWN dump'}")
        elif args.command == "tiles":
            name = f"tiles_{args.offset:06X}_{args.bpp}bpp.png"
            out = args.out or rom_module.HOME / "extracted" / name
            write_sheet(rom.data, args.offset, args.count, args.bpp, out, args.cols)
            print(out)
        elif args.command == "export":
            from .export import export_all

            folder = rom_module.HOME / "extracted"
            print(f"{len(export_all(rom.data, folder))} images saved in {folder}")
        elif args.command == "sprites":
            from .app import run
            from .viewer import SpriteScene

            run(rom, scene_type=SpriteScene)
        elif args.command == "sounds":
            from .app import run
            from .viewer import SoundScene

            run(rom, scene_type=SoundScene)
        else:
            from .app import run
            from .game import GameScene

            run(rom, scene_type=GameScene, windowed=args.window, level=getattr(args, "level", None))
    except (rom_module.RomError, ValueError) as exc:
        tell(str(exc))
        return 1
    return 0

"""Locate the player's own ROM and read its Satellaview header.

Offsets in this project are file offsets into the 1 MiB image, never CPU addresses.
"""
from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass, replace
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
# Where the ROM, saved games and music are. The Windows file keeps its code somewhere else.
IN_WINDOWS_FILE = "SHUBIBINMAN_HOME" in os.environ
HOME = Path(os.environ.get("SHUBIBINMAN_HOME") or PROJECT_ROOT)
KNOWN_SHA1 = "4b6d6f51173984c2f1e2f379c53174e8e5083cae"
ROM_SIZE = 0x100000
HEADER = 0xFFB0  # HiROM position; Satellaview layout, 0x30 bytes
HEADER_SIZE = 0x30


class RomError(Exception):
    """The ROM is missing or is not the one this port understands."""


@dataclass(frozen=True)
class Rom:
    data: bytes
    path: Path | None = None

    @property
    def title(self) -> str:
        raw = self.data[HEADER + 0x10 : HEADER + 0x20]
        return raw.decode("shift_jis", "replace").rstrip("\0 ")

    @property
    def sha1(self) -> str:
        return hashlib.sha1(self.data).hexdigest()

    @property
    def stored_checksum(self) -> int:
        return int.from_bytes(self.data[HEADER + 0x2E : HEADER + 0x30], "little")

    @property
    def computed_checksum(self) -> int:
        """Satellaview checksums leave out the header itself."""
        header = self.data[HEADER : HEADER + HEADER_SIZE]
        return (sum(self.data) - sum(header)) & 0xFFFF


def parse(data: bytes) -> Rom:
    if len(data) == ROM_SIZE + 512:  # copier header
        data = data[512:]
    if len(data) != ROM_SIZE:
        raise RomError(f"Expected a {ROM_SIZE}-byte ROM, got {len(data)} bytes.")
    rom = Rom(data)
    if rom.stored_checksum != rom.computed_checksum:
        raise RomError(
            f"Checksum mismatch: header says {rom.stored_checksum:04X}, "
            f"data gives {rom.computed_checksum:04X}."
        )
    return rom


def find(root: Path = HOME) -> Path:
    for folder in (root / "rom", root):
        for pattern in ("*.sfc", "*.smc", "*.bs"):
            for path in sorted(folder.glob(pattern)):
                return path
    raise RomError(f"No ROM found. Put your .sfc file in {root}.")


def load(path: Path | None = None) -> Rom:
    path = path or find()
    try:
        return replace(parse(path.read_bytes()), path=path)
    except OSError as exc:
        raise RomError(f"Cannot read {path}: {exc.strerror}") from exc

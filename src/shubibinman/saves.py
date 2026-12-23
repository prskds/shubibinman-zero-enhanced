"""Saved games: three places, one small file each, in `saves/`. Our own; the original cannot save.

A saved game goes on from the beginning of the area it was saved in.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from .areas import AREAS
from .rom import PROJECT_ROOT

FOLDER = PROJECT_ROOT / "saves"
PLACES = 3
VERSION = 1


def _whole(value, low: int, high: int) -> bool:
    return type(value) is int and low <= value <= high


def _right(state) -> bool:
    """Is this something a game can go on from? Files can be damaged or edited."""
    if not isinstance(state, dict) or state.get("version") != VERSION:
        return False
    pairs = {"scores": 10**9, "most": 200, "health": 200}
    return (
        isinstance(state.get("area"), str) and any(area.name == state["area"] for area in AREAS)
        and all(isinstance(state.get(key), list) and len(state[key]) == 2 and all(_whole(n, 0, top) for n in state[key])
                for key, top in pairs.items())
        and min(state["most"]) > 0
        and isinstance(state.get("two_players"), bool)
        and isinstance(state.get("absent"), list) and len(state["absent"]) == 2 and all(isinstance(n, bool) for n in state["absent"])
        and not all(state["absent"])
        and _whole(state.get("credits"), 0, 99) and _whole(state.get("leader"), 0, 1) and _whole(state.get("first"), 0, 1)
        and not state["absent"][state["leader"]]
    )


def write_whole(file: Path, words: str) -> bool:
    """The old file stays whole until the new one is written."""
    new = file.with_suffix(".new")
    try:
        file.parent.mkdir(exist_ok=True)
        new.write_text(words, encoding="utf-8")
        os.replace(new, file)
    except OSError:
        return False
    return True


class Saves:
    def __init__(self, folder: Path = FOLDER) -> None:
        self.folder = folder

    def _file(self, place: int) -> Path:
        return self.folder / f"game{place + 1}.json"

    def load(self, place: int) -> dict | None:
        try:
            state = json.loads(self._file(place).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return state if _right(state) else None

    def save(self, place: int, state: dict) -> bool:
        return write_whole(self._file(place), json.dumps({"version": VERSION, **state}))

    @staticmethod
    def describe(state: dict | None) -> str:
        if state is None:
            return "EMPTY"
        level = next(area.level for area in AREAS if area.name == state["area"])
        score = max(score for score, absent in zip(state["scores"], state["absent"]) if not absent)
        return f"LEVEL {level} {state['area']:12} {2 if state['two_players'] else 1}P{score:8}"

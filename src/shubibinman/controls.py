"""Keyboard and gamepad, as the console's buttons. Each player's can be changed; they are kept in `saves/controls.json`.

A key is a pygame number. What is on a gamepad has a name: "b0" is a button, "a4+" an axis and its direction,
"h0l" a direction of a hat, which is what a D-pad often is.
"""
from __future__ import annotations

import json
from pathlib import Path

import pygame

from .saves import FOLDER, write_whole

KEYS = {
    pygame.K_LEFT: "left", pygame.K_RIGHT: "right", pygame.K_UP: "up", pygame.K_DOWN: "down",
    pygame.K_a: "Y", pygame.K_z: "B", pygame.K_SPACE: "B", pygame.K_s: "X", pygame.K_x: "A",
    pygame.K_q: "L", pygame.K_w: "R", pygame.K_RETURN: "start", pygame.K_KP_ENTER: "start",
    pygame.K_LSHIFT: "select", pygame.K_RSHIFT: "select",
}
SECOND_KEYS = {
    pygame.K_j: "left", pygame.K_l: "right", pygame.K_i: "up", pygame.K_k: "down", pygame.K_n: "B", pygame.K_b: "Y",
    pygame.K_u: "start",
}
# Xbox layout: A jumps and X attacks, where B and Y sit on the console's pad.
PAD = {
    "h0l": "left", "h0r": "right", "h0u": "up", "h0d": "down",
    "b0": "B", "b1": "A", "b2": "Y", "b3": "X", "b4": "L", "b5": "R", "b6": "select", "b7": "start",
}
STICK_MOVES = {"a0-": "left", "a0+": "right", "a1-": "up", "a1+": "down"}  # always, besides what is chosen
BUTTONS = frozenset({*KEYS.values()})
BOTH = (("LEFT", "left"), ("RIGHT", "right"), ("UP", "up"), ("DOWN", "down"), ("JUMP", "B"), ("ATTACK", "Y"), ("START", "start"))
ACTIONS = BOTH + (("CHANGE HERO", "select"), ("PREVIOUS AREA", "L"), ("NEXT AREA", "R")), BOTH  # what each player can do
KEYBOARD, GAMEPAD = "keyboard", "gamepad"
RESERVED = frozenset({pygame.K_ESCAPE, pygame.K_F11, pygame.K_m, pygame.K_h, pygame.K_r, pygame.K_t})  # see app.py
MENU_KEYS = {  # work in the menu whatever was chosen, so that nobody gets stuck
    pygame.K_LEFT: "left", pygame.K_RIGHT: "right", pygame.K_UP: "up", pygame.K_DOWN: "down",
    pygame.K_RETURN: "start", pygame.K_KP_ENTER: "start",
}
STICK = 0.5
VERSION = 1

# The game's letters lack some signs.
KEY_NAMES = {
    pygame.K_LEFT: "ARROW LEFT", pygame.K_RIGHT: "ARROW RIGHT", pygame.K_UP: "ARROW UP", pygame.K_DOWN: "ARROW DOWN",
    pygame.K_LEFTBRACKET: "L BRACKET", pygame.K_RIGHTBRACKET: "R BRACKET", pygame.K_BACKSLASH: "BACKSLASH",
    pygame.K_BACKQUOTE: "BACKQUOTE", pygame.K_HASH: "HASH", pygame.K_LESS: "LESS", pygame.K_GREATER: "GREATER",
    pygame.K_RETURN: "ENTER", pygame.K_KP_ENTER: "NUM ENTER", pygame.K_KP_PLUS: "NUM +", pygame.K_KP_MINUS: "NUM -",
    pygame.K_KP_MULTIPLY: "NUM *", pygame.K_KP_DIVIDE: "NUM /", pygame.K_KP_PERIOD: "NUM .",
}
XBOX = ("A", "B", "X", "Y", "LB", "RB", "BACK", "START", "L STICK", "R STICK")
HAT = {"l": "D-PAD LEFT", "r": "D-PAD RIGHT", "u": "D-PAD UP", "d": "D-PAD DOWN"}


def key_name(key: int) -> str:
    if key in KEY_NAMES:
        return KEY_NAMES[key]
    name = pygame.key.name(key).upper()
    if name.startswith("[") and name.endswith("]"):
        return "NUM " + name[1:-1]
    name = name.replace("LEFT ", "L ").replace("RIGHT ", "R ")
    plain = name and all(letter.isascii() and (letter.isalnum() or letter in " -=;',./*+") for letter in name)
    return name if plain else f"KEY {key}"


def _is_input(name) -> bool:
    if not isinstance(name, str) or len(name) < 2:
        return False
    kind, number, way = name[0], name[1:], ""
    if kind != "b":
        number, way = name[1:-1], name[-1]
    return number.isascii() and number.isdigit() and way in {"b": ("",), "a": ("+", "-"), "h": tuple("lrud")}.get(kind, ())


class Controls:
    """Works from events, so that a tap shorter than a frame still counts."""

    def __init__(self, file: Path | None = None) -> None:
        self.file = file  # where the choices are kept; None keeps them nowhere
        self.reset()
        self.keys: set[int] = set()
        self.tapped: set[str] = set()  # pressed since the last frame
        self.pads: dict[int, object] = {}
        self.two = False  # whether the second player has buttons of their own
        self.second_tapped: set[str] = set()
        self.in_menu = False
        self.waiting: tuple[int, str, str] | None = None  # player, device and the button that gets a new key
        self.message = ""  # what came of that
        self.quiet: str | None = None  # what was just chosen on a gamepad: nothing more happens until it is let go
        self._load()

    # What is chosen

    def reset(self) -> None:
        self.chosen = [{KEYBOARD: dict(KEYS), GAMEPAD: dict(PAD)}, {KEYBOARD: dict(SECOND_KEYS), GAMEPAD: dict(PAD)}]
        self.swapped = False  # the gamepads

    def _load(self) -> None:
        try:
            state = json.loads(self.file.read_text(encoding="utf-8")) if self.file else None
            if not state or state["version"] != VERSION or not isinstance(state["swapped"], bool):
                return
            chosen = [
                {KEYBOARD: {int(key): button for key, button in player[KEYBOARD].items()}, GAMEPAD: dict(player[GAMEPAD])}
                for player in state["players"]
            ]
            if self._right(chosen):
                self.chosen, self.swapped = chosen, state["swapped"]
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass  # damaged or edited: the usual ones

    @staticmethod
    def _right(chosen) -> bool:
        """Does everything have a key, and no key two meanings?"""
        if len(chosen) != 2 or set(chosen[0][KEYBOARD]) & set(chosen[1][KEYBOARD]):
            return False
        for number, player in enumerate(chosen):
            needed = {button for _, button in ACTIONS[number]}
            if RESERVED & set(player[KEYBOARD]) or not all(map(_is_input, player[GAMEPAD])):
                return False
            if any(not needed <= set(table.values()) <= BUTTONS for table in player.values()):
                return False
        return True

    def save(self) -> bool:
        if self.file is None:
            return True
        return write_whole(self.file, json.dumps({"version": VERSION, "swapped": self.swapped, "players": self.chosen}))

    def names(self, player: int, device: str, button: str) -> str:
        inputs = [key for key, name in self.chosen[player][device].items() if name == button]
        return " / ".join(key_name(key) if device == KEYBOARD else self._pad_name(player, key) for key in inputs)

    def _pad_name(self, player: int, name: str) -> str:
        number = int(name[1:] if name[0] == "b" else name[1:-1])
        if name[0] == "h":
            return HAT[name[-1]]
        others = [pad for pad in (self.pads.get(self._pad_of(player)),) if pad and hasattr(pad, "get_name")]
        xbox = all("box" in pad.get_name().lower() or "xinput" in pad.get_name().lower() for pad in others)
        if name[0] == "b":
            return XBOX[number] if xbox and number < len(XBOX) else f"BUTTON {number + 1}"
        if xbox and number in (4, 5):
            return "LT" if number == 4 else "RT"
        return f"AXIS {number + 1}{name[-1]}"

    def wait_for(self, player: int, device: str, button: str) -> None:
        """The next key, or button of a gamepad, is for this."""
        self.waiting, self.message = (player, device, button), ""

    def give(self, player: int, device: str, button: str, new) -> None:
        """The button gets this one key. Whatever lost it by that gets one of the old ones."""
        table = self.chosen[player][device]
        old = [key for key, name in table.items() if name == button]
        owners = [player] if device == GAMEPAD else [0, 1]  # everybody has a gamepad of their own
        for owner in owners:
            theirs = self.chosen[owner][device]
            lost = theirs.pop(new, None)
            needed = (owner, lost) != (player, button) and lost in {name for _, name in ACTIONS[owner]}
            if needed and lost not in theirs.values():
                theirs[next(key for key in old if key != new)] = lost
        for key in old:
            if table.get(key) == button:
                del table[key]
        table[new] = button

    def catch(self, event) -> bool:
        """While waiting: take the key or button. Says whether the event is used up."""
        if self.waiting is None:
            return False
        player, device, button = self.waiting
        new = None
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self.waiting = None
                return True
            if device == GAMEPAD:
                return True
            if event.key in RESERVED:
                self.message = f"{key_name(event.key)} IS TAKEN BY THE GAME"
                return True
            new = event.key
        elif device == GAMEPAD:
            new = self._pressed(event)
        if new is None:
            return event.type in (pygame.JOYBUTTONDOWN, pygame.JOYHATMOTION, pygame.JOYAXISMOTION)
        self.give(player, device, button, new)
        self.waiting, self.quiet = None, new if device == GAMEPAD else None
        self.message = "" if self.save() else "COULD NOT SAVE"
        return True

    @staticmethod
    def _pressed(event) -> str | None:
        if event.type == pygame.JOYBUTTONDOWN:
            return f"b{event.button}"
        if event.type == pygame.JOYHATMOTION and any(event.value):
            x, y = event.value
            return f"h{event.hat}" + ("l" if x < 0 else "r" if x else "u" if y > 0 else "d")
        if event.type == pygame.JOYAXISMOTION and event.axis > 1:  # the first two are the stick that moves
            if event.value > STICK:
                return f"a{event.axis}+"
            if event.value < -STICK and event.axis < 4:  # those after are triggers, which rest at -1
                return f"a{event.axis}-"
        return None

    # What is pressed

    def menu(self, is_open: bool) -> None:
        if is_open != self.in_menu:
            self.in_menu = is_open
            self.keys.clear()  # some mean something else now

    def _key(self, player: int, key: int) -> str | None:
        if self.in_menu and key in MENU_KEYS:
            return MENU_KEYS[key] if player == 0 else None
        return self.chosen[player][KEYBOARD].get(key)

    def event(self, event) -> None:
        if event.type == pygame.KEYDOWN:
            self.keys.add(event.key)
            first, second = self._key(0, event.key), self._key(1, event.key)
            if first:
                self.tapped.add(first)
            if second and (self.two or second == "start"):
                self.second_tapped.add(second)
        elif event.type == pygame.KEYUP:
            self.keys.discard(event.key)
        elif event.type == pygame.WINDOWFOCUSLOST:
            self.keys.clear()  # the key up would go to another window
        elif event.type == pygame.JOYDEVICEADDED:
            pad = pygame.joystick.Joystick(event.device_index)
            self.pads[pad.get_instance_id()] = pad
        elif event.type == pygame.JOYDEVICEREMOVED:
            self.pads.pop(event.instance_id, None)
        elif event.type == pygame.JOYBUTTONDOWN and not self.quiet:
            name = f"b{event.button}"
            second = event.instance_id == self.second_pad() and (
                self.two or len(self.pads) > 1 and self.chosen[1][GAMEPAD].get(name) == "start")  # wants to join
            button = self.chosen[second][GAMEPAD].get(name)
            if button:
                (self.second_tapped if second else self.tapped).add(button)

    def _hush(self) -> bool:
        """Is there nothing to hear, because of choosing?"""
        if self.quiet and not any(pad and self._down(pad, self.quiet) for pad in self.pads.values()):
            self.quiet = None
        return self.quiet is not None or self.waiting is not None

    def frame(self) -> frozenset[str]:
        """The buttons for one game frame."""
        held = {self._key(0, key) for key in self.keys} - {None} | self.tapped
        self.tapped = set()
        if self._hush():
            return frozenset()
        other = self.second_pad() if self.two else None
        return frozenset(held).union(*(self._pad(pad, 0) for number, pad in self.pads.items() if number != other))

    def second(self) -> frozenset[str]:
        """The second player's buttons for one game frame."""
        held = {self._key(1, key) for key in self.keys} - {None} if self.two else set()
        held |= self.second_tapped
        self.second_tapped = set()
        if self._hush():
            return frozenset()
        if self.two and self.second_pad() is not None:
            held |= self._pad(self.pads[self.second_pad()], 1)
        return frozenset(held)

    def second_pad(self) -> int | None:
        """The last gamepad connected: with only one, the first player has the keyboard. The other way round if swapped."""
        if self.swapped:
            return min(self.pads) if len(self.pads) > 1 else None
        return max(self.pads, default=None)

    def _pad_of(self, player: int) -> int | None:
        second = self.second_pad()
        if player == 1:
            return second
        return next((number for number in self.pads if number != second), second)

    @staticmethod
    def _down(pad, name: str) -> bool:
        if name[0] == "b":
            return int(name[1:]) < pad.get_numbuttons() and bool(pad.get_button(int(name[1:])))
        number, way = int(name[1:-1]), name[-1]
        if name[0] == "a":
            return number < pad.get_numaxes() and pad.get_axis(number) * (1 if way == "+" else -1) > STICK
        if number >= pad.get_numhats():
            return False
        x, y = pad.get_hat(number)
        return {"l": x < 0, "r": x > 0, "u": y > 0, "d": y < 0}[way]

    def _pad(self, pad, player: int) -> set[str]:
        if not pad:
            return set()
        held = {button for name, button in self.chosen[player][GAMEPAD].items() if self._down(pad, name)}
        if not held & {"left", "right"}:  # the D-pad goes before the stick
            held |= {STICK_MOVES[name] for name in ("a0-", "a0+") if self._down(pad, name)}
        if not held & {"up", "down"}:
            held |= {STICK_MOVES[name] for name in ("a1-", "a1+") if self._down(pad, name)}
        return held


def players_controls() -> Controls:
    return Controls(FOLDER / "controls.json")

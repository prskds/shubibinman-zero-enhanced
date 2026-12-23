"""Keyboard and gamepad, as the console's buttons."""
from __future__ import annotations

import pygame

KEYS = {
    pygame.K_LEFT: "left", pygame.K_RIGHT: "right", pygame.K_UP: "up", pygame.K_DOWN: "down",
    pygame.K_a: "Y", pygame.K_z: "B", pygame.K_SPACE: "B", pygame.K_s: "X", pygame.K_x: "A",
    pygame.K_q: "L", pygame.K_w: "R", pygame.K_RETURN: "start", pygame.K_KP_ENTER: "start",
    pygame.K_RSHIFT: "select", pygame.K_LSHIFT: "select",
}
SECOND_KEYS = {
    pygame.K_j: "left", pygame.K_l: "right", pygame.K_i: "up", pygame.K_k: "down", pygame.K_n: "B", pygame.K_b: "Y",
    pygame.K_u: "start",
}
# Xbox layout: A jumps and X attacks, where B and Y sit on the console's pad.
PAD_BUTTONS = {0: "B", 1: "A", 2: "Y", 3: "X", 4: "L", 5: "R", 6: "select", 7: "start"}
STICK = 0.5


class Controls:
    """Works from events, so that a tap shorter than a frame still counts."""

    def __init__(self) -> None:
        self.keys: set[int] = set()
        self.tapped: set[str] = set()  # pressed since the last frame
        self.pads: dict[int, object] = {}
        self.two = False  # whether the second player has buttons of their own
        self.second_tapped: set[str] = set()

    def event(self, event) -> None:
        if event.type == pygame.KEYDOWN and event.key in KEYS:
            self.keys.add(event.key)
            self.tapped.add(KEYS[event.key])
        elif event.type == pygame.KEYDOWN and event.key in SECOND_KEYS:
            self.keys.add(event.key)
            if self.two or SECOND_KEYS[event.key] == "start":
                self.second_tapped.add(SECOND_KEYS[event.key])
        elif event.type == pygame.KEYUP:
            self.keys.discard(event.key)
        elif event.type == pygame.WINDOWFOCUSLOST:
            self.keys.clear()  # the key up would go to another window
        elif event.type == pygame.JOYDEVICEADDED:
            pad = pygame.joystick.Joystick(event.device_index)
            self.pads[pad.get_instance_id()] = pad
        elif event.type == pygame.JOYDEVICEREMOVED:
            self.pads.pop(event.instance_id, None)
        elif event.type == pygame.JOYBUTTONDOWN and event.button in PAD_BUTTONS:
            second = event.instance_id == self.second_pad() and (
                self.two or len(self.pads) > 1 and PAD_BUTTONS[event.button] == "start")  # wants to join
            mine = self.second_tapped if second else self.tapped
            mine.add(PAD_BUTTONS[event.button])

    def frame(self) -> frozenset[str]:
        """The buttons for one game frame."""
        held = {KEYS[key] for key in self.keys if key in KEYS} | self.tapped
        self.tapped = set()
        other = self.second_pad() if self.two else None
        return frozenset(held).union(*(self._pad(pad) for number, pad in self.pads.items() if number != other))

    def second(self) -> frozenset[str]:
        """The second player's buttons for one game frame."""
        held = {SECOND_KEYS[key] for key in self.keys if key in SECOND_KEYS} if self.two else set()
        held |= self.second_tapped
        self.second_tapped = set()
        if self.two and self.second_pad() is not None:
            held |= self._pad(self.pads[self.second_pad()])
        return frozenset(held)

    def second_pad(self) -> int | None:
        """The last gamepad connected: with only one, the first player has the keyboard."""
        return max(self.pads, default=None)

    @staticmethod
    def _pad(pad) -> set[str]:
        held: set[str] = set()
        if pad:
            held |= {name for button, name in PAD_BUTTONS.items() if button < pad.get_numbuttons() and pad.get_button(button)}
            across = pad.get_axis(0) if pad.get_numaxes() > 1 else 0
            down = pad.get_axis(1) if pad.get_numaxes() > 1 else 0
            for i in range(pad.get_numhats()):
                x, y = pad.get_hat(i)
                across, down = x or across, -y or down
            held |= {"right"} if across > STICK else {"left"} if across < -STICK else set()
            held |= {"down"} if down > STICK else {"up"} if down < -STICK else set()
        return held

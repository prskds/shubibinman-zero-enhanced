"""Window, input and the fixed-rate game loop."""
from __future__ import annotations

import pygame

from .controls import Controls, players_controls
from .hd import FACTOR, HdScreen, load_book
from .rom import PROJECT_ROOT, Rom
from .talks import language
from .sound import RATE, Player

SCREEN = (400, 224)  # widescreen, about 16:9; the original shows 256x224
SCALE = 4  # even, so that HD pixels are square
SMALL_SCALE = 2  # for displays without room for that
FPS = 60.0988  # SNES NTSC; one update per console frame
MAX_CATCH_UP = 5  # drop time rather than spiral after a stall


class BootScene:
    """Temporary screen showing that the ROM, loop and input work."""

    def __init__(self, rom: Rom) -> None:
        self.rom = rom
        self.frame = 0
        self.held: frozenset[str] = frozenset()
        self.font = pygame.font.Font(None, 16)

    def update(self, held: frozenset[str]) -> None:
        self.frame += 1
        self.held = held

    def draw(self, screen: pygame.Surface) -> None:
        screen.fill((16, 16, 40))
        lines = (
            "Shubibinman Zero port",
            f"ROM {self.rom.sha1[:8]} OK",
            f"frame {self.frame}",
            "held: " + (" ".join(sorted(self.held)) or "-"),
        )
        for i, line in enumerate(lines):
            screen.blit(self.font.render(line, False, (240, 240, 240)), (16, 16 + i * 16))


def open_window(desktop: tuple[int, int], full: bool) -> pygame.Surface:
    pygame.mouse.set_visible(not full)
    if full:
        return pygame.display.set_mode(desktop, pygame.FULLSCREEN)
    large = desktop[0] >= SCREEN[0] * SCALE and desktop[1] >= SCREEN[1] * SCALE + 80  # title and task bar
    scale = SCALE if large else SMALL_SCALE
    return pygame.display.set_mode((SCREEN[0] * scale, SCREEN[1] * scale), pygame.RESIZABLE)


def run(rom: Rom, max_frames: int | None = None, scene_type=BootScene, windowed: bool = False, **options) -> int:
    """Run until the window closes; return the number of game frames simulated."""
    pygame.mixer.pre_init(RATE, -16, 2, 512)
    pygame.init()
    player = Player(rom, PROJECT_ROOT / "extracted" / "sound") if hasattr(scene_type, "song") else None
    try:
        desktop = pygame.display.get_desktop_sizes()[0]
        full = hasattr(scene_type, "song") and not windowed  # the game itself
        window = open_window(desktop, full)
        pygame.display.set_caption("Shubibinman Zero")
        screen = pygame.Surface(SCREEN)
        hd_screen = HdScreen(SCREEN, load_book())
        hd = hasattr(scene_type, "song")  # the game itself; the other scenes draw text and shapes directly
        can_hd = hd
        scene = scene_type(rom, **options)
        clock = pygame.time.Clock()
        controls = players_controls() if hasattr(scene, "controls") else Controls()
        if hasattr(scene, "controls"):
            scene.controls = controls  # its menu can change them
        pending = 0.0
        frames = 0
        while max_frames is None or frames < max_frames:
            for event in pygame.event.get():
                if controls.catch(event):  # a new key or button for something
                    continue
                escape = event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE
                if event.type == pygame.QUIT or escape and not hasattr(scene, "escape"):
                    return frames
                if escape:
                    scene.escape()  # a menu, with a way to quit in it
                    continue
                if player and event.type == pygame.KEYDOWN and event.key == pygame.K_m:
                    player.mute()
                if player and event.type == pygame.KEYDOWN and event.key == pygame.K_r:
                    player.switch()
                if can_hd and event.type == pygame.KEYDOWN and event.key == pygame.K_h:
                    hd = not hd
                if can_hd and event.type == pygame.KEYDOWN and event.key == pygame.K_t:
                    language.english = not language.english
                if event.type == pygame.KEYDOWN and (
                    event.key == pygame.K_F11 or event.key == pygame.K_RETURN and event.mod & pygame.KMOD_ALT
                ):
                    full = not full
                    window = open_window(desktop, full)
                    continue
                controls.event(event)
            pending = min(pending + clock.tick(120) * FPS / 1000, MAX_CATCH_UP)
            while pending >= 1:
                controls.two = getattr(scene, "two_players", False)
                controls.menu(getattr(scene, "menu", None) is not None)
                if hasattr(scene, "second"):
                    scene.second = controls.second()
                scene.update(controls.frame())
                if getattr(scene, "quit", False):
                    return frames
                if player:
                    player.update(scene.song, scene.sounds)
                pending -= 1
                frames += 1
            scene.draw(hd_screen if hd else screen)
            width, height = window.get_size()
            scale = max(1, min(width // SCREEN[0], height // SCREEN[1]))
            if hd and scale > 1:
                scale -= scale % FACTOR
            size = (SCREEN[0] * scale, SCREEN[1] * scale)
            window.fill((0, 0, 0))
            window.blit(
                pygame.transform.scale(hd_screen.surface if hd else screen, size),
                ((width - size[0]) // 2, (height - size[1]) // 2),
            )
            pygame.display.flip()
        return frames
    finally:
        if player:
            player.close()
        pygame.quit()

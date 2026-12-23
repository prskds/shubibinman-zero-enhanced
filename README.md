# Shubibinman Zero, in Python

An unofficial, reverse-engineered Python port of *BS Kaizou Choujin Shubibinman Zero*, in widescreen and with optional
HD graphics. The game code is written from scratch. Graphics and sound are read from your own copy of the ROM, which is
**not included**. The HD graphics come as patches that hold only what differs from the original art, so they need the ROM too.

| | |
|---|---|
| ![The street in level 1](docs/images/street.png) | ![The octopus in the aquarium](docs/images/aquarium.png) |
| ![The forest in level 3](docs/images/forest.png) | ![The lava cave in level 4](docs/images/lava-cave.png) |
| ![Blades and a hover platform in the palace](docs/images/palace.png) | ![Master in the big top](docs/images/big-top.png) |

*Taken from the port with the HD graphics on, while it plays itself.*

**Status:** all six levels can be played from start to finish, each with its bosses, items, scores, credits, music and
sound effects. After the opening scenes comes the title screen: choose 1PLAYER, where the computer plays the second hero,
or 2PLAYERS. Left alone for half a minute, it plays itself until you press a key. After the last boss come the ending and
the staff roll.

Where enemies stand, how strong they are, how the bosses fight and how platforms and traps move follow the rules found in
the ROM. The story is told in English, in a new translation; T switches to the original Japanese. After the staff roll
your score gets its place in the ranking. A few sounds and small timings are guesses, and the words of the theme song are left out.

## Playing

1. Install Python 3.11+ and pygame: `py -m pip install pygame`
2. Put your `.sfc` file in `rom/` or in this folder.
3. Run `py run.py`

- `py run.py play 3` skips the title and starts at level 3 (1 to 6); it plays itself until you press a key

- `py run.py sounds` plays every song and sample
- `py run.py export` saves every decoded graphic to `extracted/`
- `py run.py sprites` browses the heroes' animation frames

## Controls and view

The view is widescreen (400x224), so it shows more of the level than the original 256x224.

Arrows run, Z or Space jumps, A attacks (hold, then release, for a charge shot), down crouches, down + Z drops
through a platform, Shift swaps hero. The longer you hold jump, the higher it goes. W skips to the next area and Q goes back one.
With two players, the second hero uses J and L to run, N to jump, B to attack and K to crouch, or the last gamepad
connected. Shift does not swap heroes then.

| Move | How |
|---|---|
| Raita's row of four blows | attack again after each one that hits |
| Low attack | down + attack |
| Raita's rising blow | forward, down, forward + attack, quickly |
| Azuki's dash | in the air, attack, then attack again while holding a direction |
| Joint attack | hit your partner with a charge shot while they are charging one |

H turns the HD graphics off and on. They are patches in `hd/`, applied to the pictures from your ROM while you play; without them the game shows the original
pictures enlarged.
Enter pauses, and continues when you run out of life, as long as there are credits. M turns the sound off and on.
T changes the talks between English and Japanese. During a talk, jump or attack hurries it along and Enter skips it.
Songs are made from the ROM the first time they are needed (a few seconds) and kept in `extracted/sound/`.

On a gamepad (Xbox layout) A jumps, X attacks, Start pauses, Back swaps hero, and LB and RB change area.

All buttons: arrows, Z = B, A = Y, X = A, S = X, Q/W = L/R, Enter = Start, Shift = Select, Esc quits.
See [docs/findings.md](docs/findings.md) for what is known about the ROM.

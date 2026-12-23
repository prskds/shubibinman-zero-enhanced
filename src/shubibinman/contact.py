"""Who hits whom. A blow is a point in front of whoever strikes, and it lands if it is inside a box of the other one
(ROM 0x20401-0x204A5 for enemies, 0x204A9-0x20560 for heroes). Bodies push each other apart: 0x208C3-0x20A00.
"""
from __future__ import annotations

STANDING, LOW = (-8, 16, -27, 27), (-9, 18, -15, 15)  # the heroes' boxes: ROM 0x1815F, 0x18167
MOST_PUSH = 3


def boxes_of(enemy) -> list[tuple[float, float, float, float]]:
    """Left, top, width and height of everything that can be hit, on the map."""
    if hasattr(enemy, "boxes"):
        return enemy.boxes()
    box = getattr(enemy, "box", None)
    if box is None:
        half, tall = getattr(enemy, "half", 8), getattr(enemy, "tall", 30)
        box = -half, 2 * half, -tall, tall
    return [(enemy.x + box[0], enemy.y + box[2], box[1], box[3])]


def inside(boxes, x: float, y: float, wide: float = 0) -> bool:
    return any(left - wide < x <= left + width + wide and top - wide < y <= top + height + wide
               for left, top, width, height in boxes)


def box_of_hero(hero) -> tuple[float, float, float, float]:
    left, width, top, height = LOW if hero.low else STANDING
    return hero.x + left, hero.y + top, width, height


def struck(hero, x: float, y: float, wide: float = 0) -> bool:
    return inside([box_of_hero(hero)], x, y, wide)


def aside(hero, enemy) -> float:
    """How far it is from the hero's middle to the nearest edge of the enemy; negative to the left, 0 inside."""
    left, _, width, _ = min(boxes_of(enemy), key=lambda box: abs(box[0] + box[2] / 2 - hero.x))
    return max(0.0, left - hero.x) + min(0.0, left + width - hero.x)


def in_reach(hero, enemy) -> bool:
    """Is any part of it at a height where a blow from the ground lands?"""
    return any(top < hero.y - 10 and top + height > hero.y - 24 for _, top, _, height in boxes_of(enemy))


def push(hero, enemy, world) -> None:
    """Two bodies that overlap move apart, each by half, and never far at once."""
    left, top, width, height = box_of_hero(hero)
    for other_left, other_top, other_width, other_height in boxes_of(enemy)[:1]:
        if top >= other_top + other_height or other_top >= top + height:
            continue
        rightward, leftward = other_left + other_width - left, left + width - other_left
        if rightward <= 0 or leftward <= 0:
            continue
        far = min(rightward, leftward)
        while far >= MOST_PUSH:
            far /= 2
        way = 1 if rightward < leftward else -1
        if not world.blocked(hero.x + way * far, hero.y):
            hero.x += way * far
        if not enemy.is_boss and not world.blocked(enemy.x - way * far, enemy.y) \
                and world.floor(enemy.x - way * (far + 8), enemy.y, enemy.y) is not None:
            enemy.x -= way * far


def overlap(one, other) -> bool:
    return one[0] < other[0] + other[2] and other[0] < one[0] + one[2] and one[1] < other[1] + other[3] and other[1] < one[1] + one[3]

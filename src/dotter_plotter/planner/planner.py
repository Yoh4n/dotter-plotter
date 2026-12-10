"""Turn a True/False dot grid into an ordered list of machine instructions.

All positions are in mm on the paper, (0, 0) = image top-left.
The planner knows nothing about steppers; the machine converts mm to steps.
"""

import math
from dataclasses import dataclass

from dotter_plotter.config import (
    PULSE_US,
    RELEASE_MS,
    SETTLE_MS,
    SPEED_MM_S,
    X_LEFT_CLEARANCE_MM,
    X_PRELOAD_MM,
)


@dataclass
class Move:
    x: float
    y: float


@dataclass
class Dot:
    pulse_us: int


def plan(dots, pw, ph):
    """dots: 2D bool array, shape (rows, cols), spread over a pw x ph mm area.
    Returns a list of Move/Dot. Starts and ends parked in the middle."""
    rows, cols = dots.shape
    if not dots.any():
        raise ValueError("Nothing to print: the image has no dots.")

    dx = pw / max(cols - 1, 1)
    dy = ph / max(rows - 1, 1)

    commands = []
    y_now = ph / 2

    for col in range(cols):
        ys = dots[:, col].nonzero()[0]
        if len(ys) == 0:
            continue  # empty column: skip

        x = col * dx

        # Preload: come at the column from the left so X backlash is always
        # taken up the same way. Near the left edge the paper clamp limits it.
        preload = min(X_PRELOAD_MM, x + X_LEFT_CLEARANCE_MM)
        commands.append(Move(x - preload, y_now))

        # Start from whichever end of the column is closer (zigzag).
        top, bottom = ys[0] * dy, ys[-1] * dy
        if abs(bottom - y_now) < abs(top - y_now):
            ys = ys[::-1]

        for row in ys:
            y_now = float(row * dy)
            commands.append(Move(x, y_now))
            commands.append(Dot(PULSE_US))

    commands.append(Move(pw / 2, ph / 2))
    return commands


def summarize(commands):
    """Dot count, travel distance and a rough time estimate for a plan."""
    park = commands[-1]  # every plan starts and ends parked at the same spot
    x, y = park.x, park.y
    travel_mm = 0.0
    dot_count = 0
    dot_s = 0.0

    for c in commands:
        if isinstance(c, Move):
            travel_mm += math.hypot(c.x - x, c.y - y)
            x, y = c.x, c.y
        else:
            dot_count += 1
            dot_s += (SETTLE_MS + RELEASE_MS) / 1000 + c.pulse_us / 1_000_000

    move_s = travel_mm / SPEED_MM_S
    return {
        "dots": dot_count,
        "travel_mm": round(travel_mm),
        "minutes": round((move_s + dot_s) / 60, 1),
    }

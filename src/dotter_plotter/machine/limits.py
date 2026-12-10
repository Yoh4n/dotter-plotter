"""Safety checks shared by the simulator and the real machine."""

from dotter_plotter.config import MAX_PH, MAX_PW, X_LEFT_CLEARANCE_MM

EPS = 1e-6  # allow tiny float rounding at the edges


def check_move(x, y):
    if not (-X_LEFT_CLEARANCE_MM - EPS <= x <= MAX_PW + EPS and -EPS <= y <= MAX_PH + EPS):
        raise ValueError(f"Move outside work area: ({x:.2f}, {y:.2f}) mm")


def check_dot(x):
    if x < -EPS:
        raise ValueError(f"Dot outside the image: x = {x:.2f} mm")

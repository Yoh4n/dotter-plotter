"""Pretend printer with the same methods the real Pi machine will have.

Instead of moving motors it draws each dot onto an image, so a whole print
can be tested on the Mac. Positions are mm on the paper, (0, 0) = top-left.
"""

import math
import time

from PIL import Image, ImageDraw

from dotter_plotter.config import MAX_PH, MAX_PW, RELEASE_MS, SETTLE_MS, SPEED_MM_S
from dotter_plotter.machine.limits import check_dot, check_move


class SimMachine:
    def __init__(self, pw=MAX_PW, ph=MAX_PH, ppm=12, dot_mm=0.3, time_scale=0.0, show_path=False):
        """
        pw, ph:     print area in mm (sets the image size)
        ppm:        image pixels per mm
        dot_mm:     drawn dot diameter
        time_scale: 0 = instant, 1 = real time, 0.05 = 20x faster than real
        show_path:  also draw the pen's travel as light blue lines
        """
        self.ppm = ppm
        self.dot_mm = dot_mm
        self.time_scale = time_scale
        self.show_path = show_path

        size = (round(pw * ppm) + 1, round(ph * ppm) + 1)
        self.image = Image.new("RGB", size, "white")
        self.draw = ImageDraw.Draw(self.image)

        self.x, self.y = 0.0, 0.0
        self.homed = False
        self.dot_count = 0

    def home(self):
        self.x, self.y = 0.0, 0.0
        self.homed = True

    def move_to(self, x, y):
        self._check_homed()
        check_move(x, y)

        if self.show_path:
            self.draw.line([self._px(self.x, self.y), self._px(x, y)], fill=(200, 220, 255))

        self._wait(math.hypot(x - self.x, y - self.y) / SPEED_MM_S)
        self.x, self.y = x, y

    def dot(self, pulse_us):
        self._check_homed()
        check_dot(self.x)

        self._wait((SETTLE_MS + RELEASE_MS) / 1000 + pulse_us / 1_000_000)

        cx, cy = self._px(self.x, self.y)
        r = self.dot_mm * self.ppm / 2
        self.draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill="black")
        self.dot_count += 1

    def close(self):
        pass  # nothing to switch off; here so it matches the real machine

    def _check_homed(self):
        if not self.homed:
            raise RuntimeError("Machine is not homed.")

    def _px(self, x, y):
        return (x * self.ppm, y * self.ppm)

    def _wait(self, seconds):
        if self.time_scale:
            time.sleep(seconds * self.time_scale)

"""The real printer: 28BYJ-48 steppers on ULN2003 boards, limit switches, solenoid.

Same methods as SimMachine: home(), move_to(x, y), dot(pulse_us), close().
Positions are mm on the paper, (0, 0) = image top-left.
"""

import time

from gpiozero import Button, DigitalOutputDevice

from dotter_plotter import config as c
from dotter_plotter.machine.limits import check_dot, check_move

# The ULN2003 has no step/direction input: the Pi switches the 4 coils itself.
# Half-stepping walks through these 8 patterns (IN1, IN2, IN3, IN4);
# forwards turns the motor one way, backwards the other.
HALF_STEP = (
    (1, 0, 0, 0),
    (1, 1, 0, 0),
    (0, 1, 0, 0),
    (0, 1, 1, 0),
    (0, 0, 1, 0),
    (0, 0, 1, 1),
    (0, 0, 0, 1),
    (1, 0, 0, 1),
)


class Axis:
    """One stepper + its limit switch. Position is counted in steps from home."""

    def __init__(self, name, pins, limit_pin, steps_per_mm, home_dir, home_mm, invert):
        self.name = name
        self.coils = [DigitalOutputDevice(p) for p in pins]
        self.limit = Button(limit_pin, pull_up=True)  # switch wired to ground
        self.steps_per_mm = steps_per_mm
        self.home_dir = home_dir  # -1 or +1: which way the switch is
        self.home_mm = home_mm    # paper mm where the pen sits after homing
        self.invert = invert
        self.position = 0         # steps from home; + = towards bigger mm
        self.phase = 0            # where we are in HALF_STEP

    def at_limit(self):
        # is_pressed = the switch contacts are closed (pin pulled to ground).
        # A normally-closed switch opens when hit, so open means "at the limit".
        # That also reads a broken wire as "at the limit", which stops the motor.
        if c.LIMIT_NORMALLY_CLOSED:
            return not self.limit.is_pressed
        return self.limit.is_pressed

    def step(self, direction):
        """One half-step. direction: +1 = towards bigger mm, -1 = smaller."""
        turn = -direction if self.invert else direction
        self.phase = (self.phase + turn) % len(HALF_STEP)
        for coil, on in zip(self.coils, HALF_STEP[self.phase]):
            coil.value = on
        self.position += direction

    def steps_for(self, mm):
        """Paper mm -> target step count. Always from home, so rounding never adds up."""
        return round((mm - self.home_mm) * self.steps_per_mm)

    def move_steps(self, target):
        n = abs(target - self.position)
        direction = 1 if target > self.position else -1
        for i in range(n):
            # Ramp: start slow, speed up, slow down again before the end.
            ramp = min(i, n - 1 - i, c.RAMP_STEPS) / c.RAMP_STEPS
            rate = c.START_STEPS_PER_S + (c.MAX_STEPS_PER_S - c.START_STEPS_PER_S) * ramp
            self.step(direction)
            if self.at_limit():
                raise RuntimeError(f"{self.name} limit switch hit while moving.")
            time.sleep(1 / rate)

    def home(self):
        max_steps = round(c.HOME_SEARCH_MM * self.steps_per_mm)
        delay = 1 / c.HOME_STEPS_PER_S

        # 1. Move towards the switch until it triggers.
        for _ in range(max_steps):
            if self.at_limit():
                break
            self.step(self.home_dir)
            time.sleep(delay)
        else:
            raise RuntimeError(f"{self.name} limit switch not found.")

        # 2. Back off slowly until it releases. That exact spot is home.
        #    Approaching from the same side every time keeps home repeatable.
        for _ in range(max_steps):
            if not self.at_limit():
                break
            self.step(-self.home_dir)
            time.sleep(delay)
        else:
            raise RuntimeError(f"{self.name} limit switch stuck on.")

        self.position = 0

    def release(self):
        """All coils off: no holding torque, but no heat either."""
        for coil in self.coils:
            coil.off()

    def close(self):
        self.release()
        for device in (*self.coils, self.limit):
            device.close()


class PiMachine:
    def __init__(self):
        self.solenoid = DigitalOutputDevice(c.SOLENOID_PIN, initial_value=False)
        self.x_axis = Axis(
            "X", c.X_PINS, c.X_LIMIT_PIN, c.X_STEPS_PER_MM, c.X_HOME_DIR, c.HOME_X_MM, c.X_INVERT
        )
        self.y_axis = Axis(
            "Y", c.Y_PINS, c.Y_LIMIT_PIN, c.Y_STEPS_PER_MM, c.Y_HOME_DIR, c.HOME_Y_MM, c.Y_INVERT
        )
        self.x, self.y = c.HOME_X_MM, c.HOME_Y_MM
        self.homed = False
        self.dot_count = 0

    def home(self):
        self.solenoid.off()
        self.homed = False
        self.x_axis.home()
        self.y_axis.home()
        self.x, self.y = c.HOME_X_MM, c.HOME_Y_MM
        self.homed = True

    def move_to(self, x, y):
        self._check_homed()
        check_move(x, y)
        self.solenoid.off()
        # Almost every move in a plan is pure X or pure Y, so one axis at a time is fine.
        self.x_axis.move_steps(self.x_axis.steps_for(x))
        self.y_axis.move_steps(self.y_axis.steps_for(y))
        self.x, self.y = x, y

    def dot(self, pulse_us):
        self._check_homed()
        check_dot(self.x)
        time.sleep(c.SETTLE_MS / 1000)
        try:
            self.solenoid.on()
            time.sleep(pulse_us / 1_000_000)
        finally:
            self.solenoid.off()  # never leave it on, even if something goes wrong
        time.sleep(c.RELEASE_MS / 1000)
        self.dot_count += 1

    def close(self):
        """Solenoid off, coils off, pins released. Call this when a print ends."""
        self.solenoid.off()
        self.solenoid.close()
        self.x_axis.close()
        self.y_axis.close()

    def _check_homed(self):
        if not self.homed:
            raise RuntimeError("Machine is not homed.")

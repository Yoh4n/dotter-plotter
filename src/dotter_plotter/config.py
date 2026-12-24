import math
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_DIR / "data"
JOBS_DIR = DATA_DIR / "jobs"

# Paper: US index cards, landscape (width x height) in mm.
CARD_SIZES = {
    "3×5 in": (127.0, 76.2),
    "4×6 in": (152.4, 101.6),
    "5×8 in": (203.2, 127.0),
}
DEFAULT_CARD = "3×5 in"
MARGIN_MM = 5.0  # blank border on every side of the card


def print_area(card):
    """Print area in mm for a card name. (0, 0) is the area's top-left corner."""
    w, h = CARD_SIZES.get(card, CARD_SIZES[DEFAULT_CARD])
    return w - 2 * MARGIN_MM, h - 2 * MARGIN_MM


# The machine never moves outside the biggest print area.
MAX_PW, MAX_PH = print_area("5×8 in")

# Planner settings (from the old Marker Printer firmware; tune on the new machine).
X_PRELOAD_MM = 5.0         # approach every column from this far left (backlash)
X_LEFT_CLEARANCE_MM = 2.5  # max travel left of the image edge (paper clamp)

# --- Hardware: Pi 4, 28BYJ-48 + ULN2003, rack and pinion ------------------
# Values marked TBD are placeholders until the parts are chosen and measured.

# Steppers (28BYJ-48, half-stepping).
STEPS_PER_REV = 4096        # nominal; the real gearbox gives ~4076. Calibrate below.
MAX_STEPS_PER_S = 600       # TBD: raise until it starts skipping steps, then back off
START_STEPS_PER_S = 200     # every move starts and ends at this rate...
RAMP_STEPS = 100            # ...and speeds up / slows down over this many steps
HOME_STEPS_PER_S = 300      # slow and steady while looking for the switch
HOME_SEARCH_MM = 150        # give up homing if the switch isn't found within this
X_INVERT = False            # TBD: flip if the axis moves the wrong way
Y_INVERT = False

# Pinion. mm per turn = pi x module x teeth.
PINION_MODULE = 1.0         # TBD
PINION_TEETH = 20           # TBD
MM_PER_REV = math.pi * PINION_MODULE * PINION_TEETH

# Steps per mm. Starts from the formula; replace with the measured value
# (command 50 mm, measure, new = old x 50 / measured).
X_STEPS_PER_MM = STEPS_PER_REV / MM_PER_REV
Y_STEPS_PER_MM = STEPS_PER_REV / MM_PER_REV

# GPIO pins (BCM numbers).
X_PINS = (17, 27, 22, 23)   # ULN2003 IN1-IN4
Y_PINS = (12, 16, 20, 21)   # ULN2003 IN1-IN4
SOLENOID_PIN = 24           # logic-level MOSFET gate (10k pull-down on the board)
X_LIMIT_PIN = 25            # switch to ground, internal pull-up
Y_LIMIT_PIN = 26
LIMIT_NORMALLY_CLOSED = True  # TBD: False for normally-open switches

# Which end each limit switch is at: -1 = min end (left / top), +1 = max end. TBD
X_HOME_DIR = -1
Y_HOME_DIR = -1

# Where the pen sits after homing, in paper mm (image top-left = 0, 0). TBD: measure.
# Switch at the left/top: a negative number, and X must be left of -X_LEFT_CLEARANCE_MM.
HOME_X_MM = -5.0
HOME_Y_MM = -5.0

# Which machine the print thread uses: "sim" on the Mac, "pi" on the printer.
MACHINE = "sim"

# --- Timing (time estimate and simulator) ---------------------------------
PULSE_US = 10000
SETTLE_MS = 40              # from the servo printer; steppers can probably go much lower
RELEASE_MS = 40
SPEED_MM_S = MAX_STEPS_PER_S / min(X_STEPS_PER_MM, Y_STEPS_PER_MM)

# Simulator speed: 0 = instant, 1 = real time, 0.05 = 20x faster than real.
SIM_TIME_SCALE = 0.05

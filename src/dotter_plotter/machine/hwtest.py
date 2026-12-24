"""Test the printer hardware one piece at a time, on the Pi.

    uv run python -m dotter_plotter.machine.hwtest switches
    uv run python -m dotter_plotter.machine.hwtest solenoid 5
    uv run python -m dotter_plotter.machine.hwtest rate        (sweep 2..30 Hz)
    uv run python -m dotter_plotter.machine.hwtest rate 12     (just 12 Hz)
    uv run python -m dotter_plotter.machine.hwtest spin X 2048
    uv run python -m dotter_plotter.machine.hwtest home
    uv run python -m dotter_plotter.machine.hwtest calibrate X 50
    uv run python -m dotter_plotter.machine.hwtest grid

Suggested order: switches, solenoid, spin (each axis), home, calibrate, grid.
"""

import argparse
import time

import numpy as np

from dotter_plotter import config as c
from dotter_plotter.machine.pi import PiMachine
from dotter_plotter.planner.planner import Move, plan


def switches(m, args):
    """Show both limit switches for 10 s. Press them by hand and watch."""
    end = time.monotonic() + 10
    while time.monotonic() < end:
        x = "HIT" if m.x_axis.at_limit() else "ok "
        y = "HIT" if m.y_axis.at_limit() else "ok "
        print(f"\rX: {x}   Y: {y}", end="", flush=True)
        time.sleep(0.1)
    print()


def solenoid(m, args):
    """Fire the solenoid a few times, 1 s apart. Nothing else moves."""
    for i in range(args.count):
        print(f"pulse {i + 1}/{args.count}")
        m.solenoid.on()
        time.sleep(c.PULSE_US / 1_000_000)
        m.solenoid.off()
        time.sleep(1)


def rate(m, args):
    """Fire bursts of 10 pulses at rising speeds. Watch the pen: the fastest rate
    where every pulse still makes a full stroke (and fully returns) is your limit."""
    pulse = c.PULSE_US / 1_000_000
    for hz in [args.hz] if args.hz else [2, 4, 6, 8, 10, 12, 15, 20, 25, 30]:
        gap = 1 / hz - pulse  # time off between pulses
        if gap <= 0:
            print(f"{hz} Hz: impossible, PULSE_US alone is {c.PULSE_US} us")
            break
        input(f"{hz:>2} Hz  (on {pulse * 1000:.1f} ms, off {gap * 1000:.1f} ms)  Enter to fire...")
        for _ in range(10):
            m.solenoid.on()
            time.sleep(pulse)
            m.solenoid.off()
            time.sleep(gap)


def spin(m, args):
    """Turn one motor by raw steps, no homing. 4096 = about one turn.
    Positive should move towards bigger mm (right / down); if not, flip X_INVERT / Y_INVERT."""
    axis = m.x_axis if args.axis == "X" else m.y_axis
    axis.move_steps(args.steps)
    print(f"{axis.name} moved {args.steps} steps")


def home(m, args):
    m.home()
    print(f"Homed. Pen is at ({m.x:.1f}, {m.y:.1f}) paper mm.")


def calibrate(m, args):
    """Move one axis a known distance, so you can measure steps_per_mm."""
    m.home()
    m.move_to(0, 0)
    input(f"Mark the pen position, then press Enter to move {args.axis} by {args.mm} mm...")
    if args.axis == "X":
        m.move_to(args.mm, 0)
        old = c.X_STEPS_PER_MM
    else:
        m.move_to(0, args.mm)
        old = c.Y_STEPS_PER_MM
    measured = float(input("How far did it actually move, in mm? "))
    print(f"Set {args.axis}_STEPS_PER_MM = {old * args.mm / measured:.3f}  (was {old:.3f})")


def grid(m, args):
    """10 x 10 dots, 5 mm apart, through the normal planner (preload included).
    Measure it: 45 mm corner to corner, straight lines, columns lined up."""
    dots = np.zeros((51, 51), bool)  # 1 mm grid over a 50 x 50 mm area
    dots[0:50:5, 0:50:5] = True      # every 5th mm -> 10 x 10 dots
    commands = plan(dots, 50, 50)
    m.home()
    for cmd in commands:
        if isinstance(cmd, Move):
            m.move_to(cmd.x, cmd.y)
        else:
            m.dot(cmd.pulse_us)
    print(f"Done: {m.dot_count} dots.")


def main():
    p = argparse.ArgumentParser(description="Printer hardware tests")
    sub = p.add_subparsers(dest="test", required=True)
    sub.add_parser("switches")
    sub.add_parser("solenoid").add_argument("count", type=int, nargs="?", default=3)
    sub.add_parser("rate").add_argument("hz", type=float, nargs="?")
    s = sub.add_parser("spin")
    s.add_argument("axis", choices=["X", "Y"])
    s.add_argument("steps", type=int)
    sub.add_parser("home")
    s = sub.add_parser("calibrate")
    s.add_argument("axis", choices=["X", "Y"])
    s.add_argument("mm", type=float, nargs="?", default=50.0)
    sub.add_parser("grid")
    args = p.parse_args()

    m = PiMachine()
    try:
        globals()[args.test](m, args)
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        m.close()  # solenoid off, coils off, whatever happened


if __name__ == "__main__":
    main()

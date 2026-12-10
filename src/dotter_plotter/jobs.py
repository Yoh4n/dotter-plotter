"""Runs one print at a time in a background thread.

The web routes call start_print() / stop_print() and read `status`.
Only one print can run: the `printing` lock is held for the whole print.
"""

import json
import threading
import time

import numpy as np

from dotter_plotter.config import JOBS_DIR, MACHINE, SIM_TIME_SCALE, print_area
from dotter_plotter.machine.simulator import SimMachine
from dotter_plotter.planner.planner import Dot, Move, plan

printing = threading.Lock()
stop_requested = threading.Event()

# Read by the /status route. Only the print thread writes to it while printing.
status = {
    "state": "idle",  # idle | printing | done | stopped | error
    "job_id": None,
    "dots_done": 0,
    "dots_total": 0,
    "message": "",
}


def start_print(job_id):
    """Start printing in the background. Returns False if already printing."""
    if not printing.acquire(blocking=False):
        return False
    stop_requested.clear()
    status.update(state="printing", job_id=str(job_id), dots_done=0, dots_total=0, message="")
    threading.Thread(target=run_print, args=(job_id,), daemon=True).start()
    return True


def stop_print():
    stop_requested.set()


def make_machine(pw, ph):
    if MACHINE == "pi":
        # Imported here, not at the top, so the Mac never needs the GPIO libraries.
        from dotter_plotter.machine.pi import PiMachine

        return PiMachine()
    return SimMachine(pw, ph, time_scale=SIM_TIME_SCALE)


def run_print(job_id):
    job_dir = JOBS_DIR / str(job_id)
    machine = drawing = None
    try:
        settings = json.loads((job_dir / "settings.json").read_text())
        pw, ph = print_area(settings.get("card"))
        commands = plan(np.load(job_dir / "dots.npy"), pw, ph)
        status["dots_total"] = sum(isinstance(c, Dot) for c in commands)

        machine = make_machine(pw, ph)
        # The progress picture always comes from a simulator. With the real
        # machine, an instant simulator follows along just to draw it.
        drawing = machine if isinstance(machine, SimMachine) else SimMachine(pw, ph)
        targets = [machine] if drawing is machine else [machine, drawing]

        for m in targets:
            m.home()
        last_save = 0.0  # save on the first instruction, so the page has an image right away

        for c in commands:
            if stop_requested.is_set():
                status.update(state="stopped", message="Stopped by user.")
                break

            for m in targets:
                if isinstance(c, Move):
                    m.move_to(c.x, c.y)
                else:
                    m.dot(c.pulse_us)
            if isinstance(c, Dot):
                status["dots_done"] += 1

            if time.monotonic() - last_save > 1:  # progress image once a second
                save_image(drawing, job_dir)
                last_save = time.monotonic()
        else:
            status["state"] = "done"

    # Catch everything on purpose: an uncaught error would end the thread
    # silently and leave status stuck on "printing".
    except Exception as e:  # noqa: BLE001
        status.update(state="error", message=str(e))

    finally:
        try:
            if drawing:
                save_image(drawing, job_dir)
            if machine:
                machine.close()  # solenoid off, coils off
        finally:
            printing.release()  # always, even if closing failed


def save_image(drawing, job_dir):
    # Write to a temp file, then rename, so the web page never reads a half-written PNG.
    tmp = job_dir / "printed.tmp.png"
    drawing.image.save(tmp)
    tmp.replace(job_dir / "printed.png")

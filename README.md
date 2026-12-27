<p align="center">
  <img src="src/dotter_plotter/web/static/logo.svg" alt="Dotter Plotter: prints photos, one dot at a time" width="568">
</p>

Dotter Plotter turns a photo into a dot drawing on an index card. A Raspberry Pi
runs a small web app: upload a photo, preview the dithered dots, press print, and
two stepper motors move a pen that a solenoid taps onto the card, one dot at a time.

## Features

- **Web app** in a 1-bit, classic Mac style: upload, live dot preview, print progress, job history.
- **Dithering:** Floyd-Steinberg, Jarvis-Judice-Ninke, Bayer 8×8, blue noise 128×128 (void-and-cluster), or plain threshold.
- **Adjustments:** contrast, brightness, and how many dots across.
- **Paper:** US index cards 3×5, 4×6 and 5×8 in, landscape, with a 5 mm margin.
- **Simulator:** with no hardware, prints are drawn on screen, so everything can be tried on a laptop.
- **Hardware tests:** command-line checks for each motor, switch and the solenoid.
- **Driver PCB:** a KiCad board made of through-hole parts that are easy to hand-solder.

## Quick start (any computer, simulated printer)

You need [uv](https://docs.astral.sh/uv/). It installs the right Python (3.15) for you.

```bash
git clone https://github.com/Yoh4n/dotter-plotter.git
cd dotter-plotter
uv run flask --app dotter_plotter.web.app run
```

Then open <http://127.0.0.1:5000>. `MACHINE = "sim"` in
[`config.py`](src/dotter_plotter/config.py) makes prints draw in the browser instead
of moving motors.

## On the Raspberry Pi

1. Set `MACHINE = "pi"` in [`config.py`](src/dotter_plotter/config.py) and check the pin numbers.
2. Start the server so other devices on the network can reach it:

   ```bash
   uv run flask --app dotter_plotter.web.app run --host 0.0.0.0
   ```

3. Open `http://<pi-address>:5000` from a phone or laptop.

Before the first print, test each part of the hardware in this order:

```bash
uv run python -m dotter_plotter.machine.hwtest switches      # press each limit switch by hand
uv run python -m dotter_plotter.machine.hwtest solenoid 5    # 5 pen taps
uv run python -m dotter_plotter.machine.hwtest rate          # fastest clean tap rate
uv run python -m dotter_plotter.machine.hwtest spin X 2048   # half a turn; then Y
uv run python -m dotter_plotter.machine.hwtest home
uv run python -m dotter_plotter.machine.hwtest calibrate X 50
uv run python -m dotter_plotter.machine.hwtest grid          # 10 × 10 dots, 5 mm apart
```

`calibrate` prints a corrected `X_STEPS_PER_MM` / `Y_STEPS_PER_MM` to paste into the config.

## Hardware

| Part | Notes |
|---|---|
| Raspberry Pi | runs the web app and drives the GPIO pins |
| 2× 28BYJ-48 5 V steppers | X and Y, rack and pinion |
| 2× ULN2003A | stepper drivers (on the PCB, or the usual small boards) |
| 12 V solenoid | taps the pen; switched by an IRLZ44N logic-level MOSFET with a flyback diode |
| 2× limit switches | normally closed, used for homing |
| 12 V supply | a USB-C PD trigger or a 12 V adapter; the PCB makes 5 V for the motors |

Pins (BCM numbers):

| Signal | GPIO |
|---|---|
| X motor IN1–IN4 | 17, 27, 22, 23 |
| Y motor IN1–IN4 | 12, 16, 20, 21 |
| Solenoid (MOSFET gate) | 24 |
| X / Y limit switch | 25 / 26 |

### Driver board

[`pcb/`](pcb) has a KiCad project for an 80 × 56 mm, 2-layer board:

- two ULN2003A drivers with JST-XH sockets for the motors
- the solenoid MOSFET circuit
- a 12 V screw terminal with reverse-polarity protection
- a RECOM R-78E 5 V regulator
- limit switch headers
- a 1×13 pin header that connects to the Pi with DuPont jumpers

The back silkscreen lists which Pi pin each header pin goes to. Ready-to-order
gerbers are in [`pcb/dotter_driver_gerbers.zip`](pcb/dotter_driver_gerbers.zip), and
the schematic is in [`pcb/dotter_driver_schematic.pdf`](pcb/dotter_driver_schematic.pdf).

## How it works

1. **Prepare:** the photo is cropped to the card, turned grayscale, adjusted, and resized to one pixel per dot.
2. **Dither:** that image becomes black or white dots.
3. **Plan:** the dots become a list of moves and taps. Every column is approached from the same side to take up gear backlash.
4. **Print:** a background thread homes the machine, then runs the plan on the real printer or the simulator. The progress image updates every second.

## Project layout

```
src/dotter_plotter/
  config.py      paper sizes, pins, speeds, calibration
  imaging/       prepare, dither, preview
  planner/       dots -> moves and taps
  machine/       Pi hardware, simulator, limits, hwtest
  web/           Flask app, templates, logo and icons
  jobs.py        runs one print at a time
data/jobs/       uploaded photos and their results
pcb/             KiCad driver board and gerbers
scripts/         make_logo.py (generates the logo and icons)
```

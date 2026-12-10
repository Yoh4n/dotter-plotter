import json
import os
import shutil
import uuid
from datetime import datetime

import numpy as np
from flask import (
    Flask,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    url_for,
)
from PIL import Image, ImageOps

from dotter_plotter import jobs
from dotter_plotter.config import CARD_SIZES, DEFAULT_CARD, JOBS_DIR, print_area
from dotter_plotter.imaging.dither import black_quantize
from dotter_plotter.imaging.prepare import apply_adjustments, prepare, sample
from dotter_plotter.imaging.preview import render_black
from dotter_plotter.planner.planner import plan, summarize

DITHERS = ("Floyd-Steinberg", "Jarvis-Judice-Ninke", "Bayer 8×8", "Blue noise 128×128", "None / threshold")
MAX_UPLOAD_MB = 10


def validate_image(file):
    if not file or not file.filename:
        raise ValueError("No file selected.")
    try:
        img = Image.open(file.stream)
        img.load()
    except (OSError, Image.DecompressionBombError) as e:
        raise ValueError("That file isn't a picture I can open. Try a JPEG or PNG.") from e
    return ImageOps.exif_transpose(img)


def job_info(job_dir):
    """What the pages need to know about one job folder."""
    return {
        "id": job_dir.name,
        "short_id": job_dir.name[:8],
        "created": datetime.fromtimestamp((job_dir / "original.png").stat().st_mtime),
        "has_preview": (job_dir / "preview.png").exists(),
        "has_printed": (job_dir / "printed.png").exists(),
    }


def list_jobs():
    """All jobs, newest upload first."""
    if not JOBS_DIR.is_dir():
        return []
    found = [job_info(d) for d in JOBS_DIR.iterdir() if (d / "original.png").exists()]
    return sorted(found, key=lambda j: j["created"], reverse=True)


def create_app():
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_MB * 1000 * 1000
    app.secret_key = os.urandom(16)  # needed for flash messages; a new one each start is fine

    @app.context_processor
    def add_printer_status():
        # Every page gets the printer status, for the badge in the nav bar.
        return {"printer": jobs.status}

    # --- Pages -------------------------------------------------------------

    @app.get("/")
    def index():
        return render_template("index.html", recent=list_jobs()[:8], total=len(list_jobs()))

    @app.get("/jobs")
    def jobs_page():
        return render_template("jobs.html", jobs_list=list_jobs())

    @app.get("/jobs/<uuid:job_id>")
    def job_page(job_id):
        job_dir = JOBS_DIR / str(job_id)
        if not (job_dir / "original.png").exists():
            abort(404)
        settings_file = job_dir / "settings.json"
        settings = json.loads(settings_file.read_text()) if settings_file.exists() else {}
        pw, ph = print_area(settings.get("card"))

        summary, plan_error = None, None
        dots_file = job_dir / "dots.npy"
        if dots_file.exists():
            try:
                summary = summarize(plan(np.load(dots_file), pw, ph))
            except ValueError as e:
                plan_error = str(e)

        return render_template(
            "job.html",
            job=job_info(job_dir),
            settings=settings,
            dithers=DITHERS,
            cards=CARD_SIZES,
            card=settings.get("card", DEFAULT_CARD),
            area=(pw, ph),
            summary=summary,
            plan_error=plan_error,
            busy=jobs.printing.locked(),
        )

    # --- Actions -----------------------------------------------------------

    @app.post("/upload")
    def upload():
        try:
            img = validate_image(request.files.get("image"))
        except ValueError as e:
            flash(str(e), "error")
            return redirect(url_for("index"))

        job_id = uuid.uuid4()
        job_dir = JOBS_DIR / str(job_id)
        job_dir.mkdir(parents=True)
        img.save(job_dir / "original.png")

        thumb = img.copy()
        thumb.thumbnail((240, 180))
        thumb.save(job_dir / "thumb.png")

        flash("Uploaded. Choose your settings and make a preview.", "info")
        return redirect(url_for("job_page", job_id=job_id))

    @app.post("/jobs/<uuid:job_id>/preview")
    def job_preview(job_id):
        job_dir = JOBS_DIR / str(job_id)
        if not job_dir.is_dir():
            abort(404)

        f = request.form
        try:
            x = min(max(int(f.get("x", 200)), 20), 300)
            contrast = min(max(float(f.get("contrast", 0)), -100), 100)
            brightness = min(max(float(f.get("brightness", 0)), -100), 100)
        except ValueError:
            flash("Dots across, contrast and brightness must be numbers.", "error")
            return redirect(url_for("job_page", job_id=job_id))

        card = f.get("card") if f.get("card") in CARD_SIZES else DEFAULT_CARD
        pw, ph = print_area(card)
        settings = {
            "card": card,
            "x": x,
            "y": round((x - 1) * ph / pw) + 1,
            "dither": f.get("dither") if f.get("dither") in DITHERS else DITHERS[0],
            "contrast": contrast,
            "brightness": brightness,
        }

        img = prepare(Image.open(job_dir / "original.png"), pw, ph)
        img = apply_adjustments(
            img, contrast=settings["contrast"], brightness=settings["brightness"]
        )
        rgb = sample(img, settings["x"], settings["y"], "Bilinear")
        dots = black_quantize(rgb, settings["dither"])
        preview = render_black(
            dots, pw, ph, settings["x"], settings["y"], dot=0.3, gain=0.0, ppm=12
        )

        preview.save(job_dir / "preview.png")
        np.save(job_dir / "dots.npy", dots[:, :, 0])
        (job_dir / "settings.json").write_text(json.dumps(settings))

        return redirect(url_for("job_page", job_id=job_id))

    @app.post("/jobs/<uuid:job_id>/print")
    def job_print(job_id):
        if not (JOBS_DIR / str(job_id) / "dots.npy").exists():
            flash("Make a preview first.", "error")
        elif not jobs.start_print(job_id):
            flash("The printer is busy with another job.", "error")
        return redirect(url_for("job_page", job_id=job_id))

    @app.post("/jobs/<uuid:job_id>/delete")
    def job_delete(job_id):
        if jobs.printing.locked() and jobs.status["job_id"] == str(job_id):
            flash("Stop the print before deleting this job.", "error")
            return redirect(url_for("job_page", job_id=job_id))
        job_dir = JOBS_DIR / str(job_id)
        if job_dir.is_dir():
            shutil.rmtree(job_dir)
        flash("Job deleted.", "info")
        return redirect(url_for("jobs_page"))

    @app.post("/stop")
    def stop():
        jobs.stop_print()
        flash("Stopping the print…", "info")
        return redirect(request.referrer or url_for("index"))

    # --- Data for the pages ------------------------------------------------

    @app.get("/status")
    def status():
        return jsonify(jobs.status)

    @app.get("/jobs/<uuid:job_id>/<any(original, preview, thumb, printed):name>.png")
    def job_image(job_id, name):
        return send_from_directory(JOBS_DIR / str(job_id), f"{name}.png")

    # --- Friendly errors ---------------------------------------------------

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("message.html", title="Not found",
                               message="That page or job doesn't exist (maybe it was deleted)."), 404

    @app.errorhandler(413)
    def too_big(_error):
        flash(f"That file is too big. The limit is {MAX_UPLOAD_MB} MB.", "error")
        return redirect(url_for("index"))

    return app

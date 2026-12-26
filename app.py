"""ClearCut: a background remover website (Flask + rembg)."""
import io
import os
import threading

from flask import Flask, jsonify, render_template, request, send_file, send_from_directory
from PIL import Image, ImageOps
from rembg import new_session, remove

MAX_UPLOAD_MB = 10
MAX_SIDE = 2000  # bigger photos are shrunk so a small server doesn't run out of memory
Image.MAX_IMAGE_PIXELS = 40_000_000

app = Flask(__name__, template_folder=".", static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_MB * 1024 * 1024

# "u2netp" is small. On a bigger server, set MODEL=u2net for cleaner edges.
MODEL = os.environ.get("MODEL", "u2netp")
session = None
lock = threading.Lock()  # one picture at a time keeps memory low


@app.get("/")
def home():
    return render_template("index.html", max_mb=MAX_UPLOAD_MB)


@app.get("/<any('style.css', 'app.js'):name>")
def asset(name):
    return send_from_directory(app.root_path, name)


@app.post("/api/remove")
def remove_background():
    global session
    file = request.files.get("image")
    if not file or not file.filename:
        return jsonify(error="Please choose a picture."), 400
    try:
        image = Image.open(file.stream)
        if image.format not in ("JPEG", "PNG", "WEBP"):
            return jsonify(error="Use a JPG, PNG or WEBP picture."), 400
        image = ImageOps.exif_transpose(image).convert("RGBA")  # keeps phone photos upright
    except Exception:
        return jsonify(error="That file is not a readable picture, or it is too large."), 400
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    try:
        with lock:
            if session is None:
                session = new_session(MODEL)
            result = remove(image, session=session)
    except Exception:
        app.logger.exception("Background removal failed")
        return jsonify(error="Could not process this picture. Please try another."), 500
    out = io.BytesIO()
    result.save(out, "PNG")
    out.seek(0)
    return send_file(out, mimetype="image/png")


@app.errorhandler(413)
def too_big(_):
    return jsonify(error=f"The picture is over {MAX_UPLOAD_MB} MB."), 413


if __name__ == "__main__":
    app.run(port=5000)

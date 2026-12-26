"""ClearCut: a background remover website (Flask + ONNX Runtime)."""
import ctypes
import gc
import io
import os
import threading

import numpy as np
import onnxruntime as ort
from flask import Flask, jsonify, render_template, request, send_file, send_from_directory
from PIL import Image, ImageChops, ImageOps

MAX_UPLOAD_MB = 10
MAX_SIDE = 1200  # bigger photos are shrunk so a small server doesn't run out of memory
Image.MAX_IMAGE_PIXELS = 40_000_000

app = Flask(__name__, template_folder=".", static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_MB * 1024 * 1024

# the small U2-Net model; the Dockerfile downloads it
MODEL_PATH = os.environ.get("MODEL_PATH", "u2netp.onnx")
session = None
lock = threading.Lock()  # one picture at a time keeps memory low


def remove(image):
    """Return the picture with its background made transparent."""
    global session
    if session is None:
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        options.enable_mem_pattern = False
        options.enable_cpu_mem_arena = False  # give memory back after each picture
        session = ort.InferenceSession(MODEL_PATH, options, providers=["CPUExecutionProvider"])
    small = image.convert("RGB").resize((320, 320), Image.Resampling.LANCZOS)
    x = np.asarray(small, dtype=np.float32)
    x /= max(float(x.max()), 1.0)
    x = (x - np.float32([0.485, 0.456, 0.406])) / np.float32([0.229, 0.224, 0.225])
    x = x.transpose(2, 0, 1)[None]
    mask = session.run(None, {session.get_inputs()[0].name: x})[0][0, 0]
    mask = (mask - mask.min()) / max(float(mask.max() - mask.min()), 1e-6)
    mask = Image.fromarray((mask * 255).astype(np.uint8)).resize(image.size, Image.Resampling.LANCZOS)
    # keep any transparency the picture already had
    image.putalpha(ImageChops.darker(image.getchannel("A"), mask))
    return image


def free_memory():
    """Hand unused memory back to the system (Linux)."""
    gc.collect()
    try:
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except (OSError, AttributeError):
        pass  # not Linux


@app.get("/")
def home():
    return render_template("index.html", max_mb=MAX_UPLOAD_MB)


@app.get("/<any('style.css', 'app.js'):name>")
def asset(name):
    return send_from_directory(app.root_path, name)


@app.post("/api/remove")
def remove_background():
    file = request.files.get("image")
    if not file or not file.filename:
        return jsonify(error="Please choose a picture."), 400
    try:
        image = Image.open(file.stream)
        if image.format not in ("JPEG", "PNG", "WEBP"):
            return jsonify(error="Use a JPG, PNG or WEBP picture."), 400
        image.draft("RGB", (MAX_SIDE, MAX_SIDE))  # decode big JPEGs at a smaller size
        image = ImageOps.exif_transpose(image).convert("RGBA")  # keeps phone photos upright
    except Exception:
        return jsonify(error="That file is not a readable picture, or it is too large."), 400
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    try:
        with lock:  # also covers saving, so only one large job runs at once
            out = io.BytesIO()
            remove(image).save(out, "PNG")
            del image
            free_memory()
    except Exception:
        app.logger.exception("Background removal failed")
        return jsonify(error="Could not process this picture. Please try another."), 500
    out.seek(0)
    return send_file(out, mimetype="image/png")


@app.errorhandler(413)
def too_big(_):
    return jsonify(error=f"The picture is over {MAX_UPLOAD_MB} MB."), 413


if __name__ == "__main__":
    app.run(port=5000)

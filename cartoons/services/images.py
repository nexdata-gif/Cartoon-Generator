"""Image helpers: validate uploads, normalise references, convert to PNG."""
from __future__ import annotations

import io

from django.conf import settings
from PIL import Image, ImageOps, UnidentifiedImageError

from .gemini import InputImage

MAX_REF_SIDE = 2048
ALLOWED_FORMATS = {"PNG", "JPEG", "WEBP", "GIF"}


class UploadError(Exception):
    pass


def validate_upload(f) -> None:
    if f.size > settings.MAX_UPLOAD_MB * 1024 * 1024:
        raise UploadError(f"That image is over {settings.MAX_UPLOAD_MB} MB. Please upload a smaller file.")
    try:
        img = Image.open(f)
        fmt = img.format
        img.verify()
    except (UnidentifiedImageError, OSError):
        raise UploadError("That file doesn't look like an image. Upload a PNG, JPG or WEBP.")
    finally:
        f.seek(0)
    if fmt not in ALLOWED_FORMATS:
        raise UploadError(f"{fmt} images aren't supported. Upload a PNG, JPG or WEBP.")


def to_input_image(field_file) -> InputImage:
    """Read an ImageField file, shrink if huge, and return bytes ready for Gemini."""
    field_file.open("rb")
    try:
        raw = field_file.read()
    finally:
        field_file.close()
    img = Image.open(io.BytesIO(raw))
    img = ImageOps.exif_transpose(img)
    if max(img.size) <= MAX_REF_SIDE and img.format in ("PNG", "JPEG"):
        return InputImage(data=raw, mime_type="image/png" if img.format == "PNG" else "image/jpeg")
    img.thumbnail((MAX_REF_SIDE, MAX_REF_SIDE))
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGBA")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return InputImage(data=buf.getvalue(), mime_type="image/png")


def ext_for(mime: str) -> str:
    return {"image/jpeg": ".jpg", "image/webp": ".webp"}.get(mime, ".png")


def as_png_bytes(field_file) -> bytes:
    field_file.open("rb")
    try:
        raw = field_file.read()
    finally:
        field_file.close()
    img = Image.open(io.BytesIO(raw))
    if img.format == "PNG":
        return raw
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()

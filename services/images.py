import uuid
from io import BytesIO
from pathlib import Path

from fastapi import HTTPException, UploadFile
from PIL import Image

UPLOAD_ROOT = Path("uploads")
PRODUCT_DIR = UPLOAD_ROOT / "products"
MAX_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 25_000_000
ALLOWED = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}


def save_product_image(file: UploadFile) -> str:
    """Validate and store an image. Returns the path relative to uploads/."""
    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="Image too large (max 5 MB)")

    try:
        with Image.open(BytesIO(data)) as img:
            fmt = img.format
            width, height = img.size
            img.verify()
    except Exception:  # any failure means this is not a usable image
        raise HTTPException(status_code=400, detail="Not a valid image")

    if fmt not in ALLOWED:
        raise HTTPException(status_code=400, detail="Only JPEG, PNG or WEBP allowed")
    if width * height > MAX_PIXELS:
        raise HTTPException(status_code=400, detail="Image dimensions too large")

    PRODUCT_DIR.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}.{ALLOWED[fmt]}"
    (PRODUCT_DIR / name).write_bytes(data)
    return f"products/{name}"


def delete_image_file(file_path: str) -> None:
    (UPLOAD_ROOT / file_path).unlink(missing_ok=True)
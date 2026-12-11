import hashlib
import io
import shutil
from pathlib import Path
from typing import Tuple

from fastapi import HTTPException, status
from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import settings

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_PIL_FORMATS = {"JPEG": ("image/jpeg", ".jpg"), "PNG": ("image/png", ".png"), "WEBP": ("image/webp", ".webp")}


def get_scan_dirs(scan_id: str) -> dict[str, Path]:
    base = (settings.STORAGE_ROOT / "inspections" / scan_id).resolve()
    if not base.is_relative_to(settings.STORAGE_ROOT.resolve()):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid scan directory path")
    dirs = {
        "base": base,
        "raw": base / "raw",
        "cropped": base / "cropped",
        "preprocessed": base / "preprocessed",
        "annotated": base / "annotated",
        "supporting": base / "supporting",
        "reports": base / "reports",
    }
    for d in dirs.values():
        d.mkdir(parents=True, exist_ok=True)
    return dirs


def validate_and_inspect_upload(
    raw_bytes: bytes,
    filename: str,
) -> Tuple[str, str, str, int, int, str]:
    """
    Validate file size, extension, real image magic bytes via Pillow, and dimensions.
    Returns (sha256, mime_type, canonical_ext, width_px, height_px, safe_original_name).
    """
    safe_name = Path(filename or "upload.jpg").name
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unsupported file extension '{ext}' for '{safe_name}'. Allowed: JPG, JPEG, PNG, WEBP.",
        )

    if len(raw_bytes) == 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Uploaded file '{safe_name}' is empty.",
        )

    if len(raw_bytes) > settings.MAX_IMAGE_SIZE_BYTES:
        max_mb = settings.MAX_IMAGE_SIZE_BYTES // (1024 * 1024)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"File '{safe_name}' exceeds maximum size of {max_mb} MB.",
        )

    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img.verify()
        with Image.open(io.BytesIO(raw_bytes)) as img2:
            img_format = img2.format
            transposed = ImageOps.exif_transpose(img2)
            width, height = transposed.size
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"File '{safe_name}' is not a valid readable image: {exc}",
        )

    if img_format not in ALLOWED_PIL_FORMATS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Detected image format '{img_format}' for '{safe_name}' is not allowed (JPG, PNG, WEBP only).",
        )

    if width < settings.MIN_IMAGE_DIMENSION_PX or height < settings.MIN_IMAGE_DIMENSION_PX:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Image '{safe_name}' ({width}x{height}px) is too small. "
                f"Minimum required dimensions are {settings.MIN_IMAGE_DIMENSION_PX}x{settings.MIN_IMAGE_DIMENSION_PX}px."
            ),
        )

    if width > settings.MAX_IMAGE_DIMENSION_PX or height > settings.MAX_IMAGE_DIMENSION_PX:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Image '{safe_name}' ({width}x{height}px) exceeds maximum dimension "
                f"of {settings.MAX_IMAGE_DIMENSION_PX}px."
            ),
        )

    sha256 = hashlib.sha256(raw_bytes).hexdigest()
    mime_type, canonical_ext = ALLOWED_PIL_FORMATS[img_format]
    return sha256, mime_type, canonical_ext, width, height, safe_name


def save_bytes_confined(target_path: Path, data: bytes) -> str:
    resolved = target_path.resolve()
    storage_root = settings.STORAGE_ROOT.resolve()
    storage_root.mkdir(parents=True, exist_ok=True)
    if not resolved.is_relative_to(storage_root):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsafe storage path")
    resolved.parent.mkdir(parents=True, exist_ok=True)
    resolved.write_bytes(data)
    return str(resolved.relative_to(storage_root)).replace("\\", "/")


def resolve_stored_path(rel_path: str) -> Path:
    storage_root = settings.STORAGE_ROOT.resolve()
    candidate = (storage_root / rel_path).resolve()
    if not candidate.is_relative_to(storage_root) or not candidate.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stored image artifact not found")
    return candidate


def delete_scan_storage(scan_id: str) -> None:
    storage_root = settings.STORAGE_ROOT.resolve()
    target = (storage_root / "inspections" / scan_id).resolve()
    if target.is_relative_to(storage_root) and target.exists():
        shutil.rmtree(target, ignore_errors=True)

"""Local file storage, content-addressed.

Uploads land at  <data_dir>/uploads/<sha256><ext>  - the same bytes are
stored once no matter how many users or reports point at them. Rendered
page images land at  <data_dir>/pages/<report_id>/<page_index>.png.

Deliberately thin functions instead of a class: at deploy time this becomes
a volume mount (DATA_DIR env) or gets swapped for object storage, and the
call sites shouldn't have to change shape.
"""

from pathlib import Path

from .config import get_settings


MIME_SUFFIX = {
    "application/pdf": ".pdf",
    "image/jpeg": ".jpg",
    "image/png": ".png",
}


def upload_path(sha256: str, suffix: str) -> Path:
    return get_settings().data_dir / "uploads" / f"{sha256}{suffix}"


def save_upload(sha256: str, suffix: str, data: bytes) -> Path:
    path = upload_path(sha256, suffix)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():  # content-addressed: same bytes = same file
        path.write_bytes(data)
    return path


def page_dir(report_id: str) -> Path:
    """Everything rendered or read from one report's pages (not created
    here: the delete path must not recreate what it removes)."""
    return get_settings().data_dir / "pages" / str(report_id)


def page_image_path(report_id: str, page_index: int) -> Path:
    path = get_settings().data_dir / "pages" / str(report_id) / f"{page_index}.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def page_raw_path(report_id: str, page_index: int, engine: str) -> Path:
    """Raw model text for a page extraction - pre-adapter evidence, same
    practice as the vlm bench runners' .raw.txt files."""
    path = (get_settings().data_dir / "pages" / str(report_id)
            / f"{page_index}.{engine}.raw.txt")
    path.parent.mkdir(parents=True, exist_ok=True)
    return path

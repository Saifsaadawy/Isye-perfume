"""Shared data layer. The public site and the admin dashboard both read and write through here."""
import io
import json
import logging
import os
import re
import secrets
import shutil
import threading
from contextlib import contextmanager
from pathlib import Path

from flask import url_for
from werkzeug.security import check_password_hash, generate_password_hash

import config

try:  # cross-process lock (Linux/macOS). Windows falls back to a thread lock.
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None

log = logging.getLogger("isye")

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(config.DATA_DIR)
UPLOAD_DIR = DATA_DIR / "uploads"
PRODUCTS_FILE = DATA_DIR / "products.json"
SETTINGS_FILE = DATA_DIR / "settings.json"
ADMIN_FILE = DATA_DIR / "admin.json"
SECRET_FILE = DATA_DIR / "secret_key"
SEED_FILE = BASE_DIR / "data" / "products.json"
STATIC_IMAGES = BASE_DIR / "static" / "images"

SIZES = ("30", "50", "100")
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
IMAGE_EXTS = ("webp", "jpg", "jpeg", "png")
_thread_lock = threading.RLock()


# ---------------------------------------------------------------- storage setup
def ensure_storage():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    if not PRODUCTS_FILE.exists():  # first run on a fresh data dir: copy the bundled catalog
        shutil.copyfile(SEED_FILE, PRODUCTS_FILE)


ensure_storage()


@contextmanager
def locked():
    """Hold this while reading-modifying-writing. Do not nest."""
    with _thread_lock:
        if fcntl is None:
            yield
            return
        with open(DATA_DIR / ".lock", "a") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle, fcntl.LOCK_UN)


def _atomic_write(path, payload):
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def _read_list(path):
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, list):
        raise ValueError("products file must contain a list")
    return data


def load_raw():
    """Read products.json; if it is corrupted, fall back to the last good backup."""
    try:
        return _read_list(PRODUCTS_FILE)
    except (OSError, ValueError) as exc:
        log.error("products.json unreadable (%s); trying backup", exc)
        return _read_list(PRODUCTS_FILE.with_name("products.json.bak"))


def save_raw(products):
    if PRODUCTS_FILE.exists():
        try:
            _read_list(PRODUCTS_FILE)  # only back up a file that is valid
            shutil.copyfile(PRODUCTS_FILE, PRODUCTS_FILE.with_name("products.json.bak"))
        except (OSError, ValueError):
            pass
    _atomic_write(PRODUCTS_FILE, products)


# ---------------------------------------------------------------- products
def normalize(item):
    """Return a clean product dict, or None if the entry is malformed."""
    try:
        slug = str(item["slug"])
        name = str(item["name"]).strip()
        category = item["category"]
        prices = {s: int(item["prices"][s]) for s in SIZES}
    except (KeyError, TypeError, ValueError):
        return None
    if not SLUG_RE.match(slug) or not name or category not in ("men", "women"):
        return None
    if any(v <= 0 for v in prices.values()):
        return None
    notes = item.get("notes") or []
    return {
        "slug": slug,
        "name": name,
        "category": category,
        "new": bool(item.get("new")),
        "featured": bool(item.get("featured")),
        "published": bool(item.get("published", True)),
        "description": str(item.get("description", "")).strip(),
        "full_description": str(item.get("full_description", "")).strip(),
        "notes": [str(n) for n in notes] if isinstance(notes, list) else [],
        "prices": prices,
    }


def product_image(slug):
    """Find the image: dashboard uploads first, then static/images. Returns (url, found)."""
    for ext in IMAGE_EXTS:
        path = UPLOAD_DIR / f"{slug}.{ext}"
        if path.is_file():
            return url_for("media", filename=path.name, v=path.stat().st_mtime_ns), True
    for ext in ("jpg", "jpeg", "png", "webp"):
        path = STATIC_IMAGES / f"{slug}.{ext}"
        if path.is_file():
            return url_for("static", filename=f"images/{path.name}", v=int(path.stat().st_mtime)), True
    return url_for("static", filename="images/placeholder.svg"), False


def get_products(include_hidden=False):
    products = []
    for item in load_raw():
        product = normalize(item)
        if product is None:
            log.warning("skipping malformed product entry: %r", item)
            continue
        if not product["published"] and not include_hidden:
            continue
        product["from_price"] = min(product["prices"].values())
        product["image_url"], product["has_image"] = product_image(product["slug"])
        products.append(product)
    return products


def delete_uploads(slug):
    for ext in IMAGE_EXTS:
        path = UPLOAD_DIR / f"{slug}.{ext}"
        if path.is_file():
            path.unlink()


def save_upload(slug, webp_bytes):
    delete_uploads(slug)
    target = UPLOAD_DIR / f"{slug}.webp"
    tmp = target.with_name(target.name + ".tmp")
    tmp.write_bytes(webp_bytes)
    os.replace(tmp, target)


# ---------------------------------------------------------------- settings
def get_settings():
    settings = {
        "whatsapp_number": config.WHATSAPP_NUMBER,
        "instagram_handle": config.INSTAGRAM_HANDLE,
        "announcement": config.ANNOUNCEMENT,
    }
    try:
        with open(SETTINGS_FILE, encoding="utf-8") as fh:
            saved = json.load(fh)
        for key in settings:
            if isinstance(saved.get(key), str) and saved[key].strip():
                settings[key] = saved[key].strip()
    except (OSError, ValueError, AttributeError):
        pass
    return settings


def save_settings(settings):
    _atomic_write(SETTINGS_FILE, settings)


# ---------------------------------------------------------------- admin credentials
def get_password_hash():
    env = os.environ.get("ISYE_ADMIN_PASSWORD_HASH", "").strip()
    if env:
        return env
    try:
        with open(ADMIN_FILE, encoding="utf-8") as fh:
            return json.load(fh).get("password_hash")
    except (OSError, ValueError, AttributeError):
        return None


def password_from_env():
    return bool(os.environ.get("ISYE_ADMIN_PASSWORD_HASH", "").strip())


def make_hash(password):
    return generate_password_hash(password)


def set_password(password):
    _atomic_write(ADMIN_FILE, {"password_hash": make_hash(password)})
    try:
        os.chmod(ADMIN_FILE, 0o600)
    except OSError:
        pass


def verify_password(password):
    stored = get_password_hash()
    return bool(stored) and check_password_hash(stored, password)


def get_secret_key():
    env = os.environ.get("ISYE_SECRET_KEY", "").strip()
    if env:
        return env
    try:
        return SECRET_FILE.read_text().strip()
    except OSError:
        key = secrets.token_hex(32)
        SECRET_FILE.write_text(key)
        try:
            os.chmod(SECRET_FILE, 0o600)
        except OSError:
            pass
        return key

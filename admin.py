"""Admin dashboard: overview, product management, settings. Uses the same store as the public site."""
import hmac
import io
import os
import re
import secrets
import time
from functools import wraps

from flask import (Blueprint, abort, flash, redirect, render_template, request,
                   session, url_for)
from PIL import Image, ImageOps, UnidentifiedImageError

import store

Image.MAX_IMAGE_PIXELS = 30_000_000  # reject decompression bombs

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")

MAX_FAILS, WINDOW = 5, 300  # 5 wrong passwords per 5 minutes per IP
_failures = {}


# ------------------------------------------------------------------ security helpers
def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)
    return session["csrf"]


@admin_bp.app_context_processor
def _inject():
    return {"csrf_token": csrf_token}


def check_csrf():
    sent = request.form.get("csrf", "")
    if not hmac.compare_digest(sent, session.get("csrf", "")):
        abort(400)


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("admin"):
            return redirect(url_for("admin.login"))
        if request.method == "POST":
            check_csrf()
        return view(*args, **kwargs)
    return wrapped


@admin_bp.after_request
def private_headers(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    response.headers["X-Frame-Options"] = "DENY"
    return response


def _blocked(ip):
    record = _failures.get(ip)
    if not record:
        return False
    count, first = record
    if time.time() - first > WINDOW:
        _failures.pop(ip, None)
        return False
    return count >= MAX_FAILS


def _register_failure(ip):
    record = _failures.get(ip)
    if record and time.time() - record[1] <= WINDOW:
        _failures[ip] = (record[0] + 1, record[1])
    else:
        _failures[ip] = (1, time.time())


# ------------------------------------------------------------------ auth
def _setup_allowed():
    """First-run password setup from the browser: only from this computer (or if explicitly allowed)."""
    return request.remote_addr in ("127.0.0.1", "::1") or os.environ.get("ISYE_ALLOW_REMOTE_SETUP") == "1"


@admin_bp.route("/setup", methods=["GET", "POST"])
def setup():
    if store.get_password_hash():  # already configured: setup page is closed
        return redirect(url_for("admin.login"))
    if not _setup_allowed():
        return render_template("admin/login.html", error=None, unconfigured=True), 403
    error = None
    if request.method == "POST":
        check_csrf()
        new = request.form.get("new", "")
        if len(new) < 10:
            error = "الباسورد لازم يكون 10 حروف على الأقل."
        elif new != request.form.get("confirm", ""):
            error = "تأكيد الباسورد مش مطابق."
        else:
            with store.locked():
                if not store.get_password_hash():
                    store.set_password(new)
            session.clear()
            session.permanent = True
            session["admin"] = True
            flash("تم إنشاء الباسورد. أنت داخل دلوقتي.")
            return redirect(url_for("admin.overview"))
    return render_template("admin/setup.html", error=error)


@admin_bp.route("/login", methods=["GET", "POST"])
def login():
    if session.get("admin"):
        return redirect(url_for("admin.overview"))
    if not store.get_password_hash():
        if _setup_allowed():
            return redirect(url_for("admin.setup"))
        return render_template("admin/login.html", error=None, unconfigured=True), 503
    ip = request.remote_addr or "?"
    if _blocked(ip):
        return render_template("admin/login.html", error="محاولات كتير غلط. استنى 5 دقايق وحاول تاني.", unconfigured=False), 429
    if request.method == "POST":
        check_csrf()
        if store.verify_password(request.form.get("password", "")):
            _failures.pop(ip, None)
            session.clear()  # new session on login
            session.permanent = True
            session["admin"] = True
            return redirect(url_for("admin.overview"))
        _register_failure(ip)
        return render_template("admin/login.html", error="كلمة المرور غلط.", unconfigured=False), 401
    return render_template("admin/login.html", error=None, unconfigured=False)


@admin_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    session.clear()
    return redirect(url_for("admin.login"))


# ------------------------------------------------------------------ overview
@admin_bp.route("/")
@login_required
def overview():
    products = store.get_products(include_hidden=True)
    stats = {
        "total": len(products),
        "published": sum(p["published"] for p in products),
        "hidden": sum(not p["published"] for p in products),
        "men": sum(p["category"] == "men" for p in products),
        "women": sum(p["category"] == "women" for p in products),
        "new": sum(p["new"] for p in products),
    }
    return render_template("admin/overview.html", stats=stats)


# ------------------------------------------------------------------ products
@admin_bp.route("/products")
@login_required
def products():
    q = request.args.get("q", "").strip()[:60]
    category = request.args.get("category", "all")
    status = request.args.get("status", "all")
    items = store.get_products(include_hidden=True)
    total = len(items)
    if q:
        items = [p for p in items if q.lower() in p["name"].lower() or q.lower() in p["slug"]]
    if category in ("men", "women"):
        items = [p for p in items if p["category"] == category]
    if status == "published":
        items = [p for p in items if p["published"]]
    elif status == "hidden":
        items = [p for p in items if not p["published"]]
    return render_template("admin/products.html", products=items, total=total,
                           q=q, category=category, status=status)


def process_image(data):
    """Validate with Pillow, fix rotation, shrink and convert to WebP. Returns bytes or None."""
    try:
        img = Image.open(io.BytesIO(data))
        if img.format not in ("JPEG", "PNG", "WEBP"):
            return None
        img.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, ValueError):
        return None
    img = ImageOps.exif_transpose(img)
    img = img.convert("RGBA" if "A" in img.getbands() else "RGB")
    img.thumbnail((1200, 1500))
    out = io.BytesIO()
    img.save(out, "WEBP", quality=82, method=4)
    return out.getvalue()


def parse_form(existing=None):
    """Validate everything server-side. Returns (product, errors, webp_bytes_or_None)."""
    f, errors = request.form, []
    name = f.get("name", "").strip()
    if not 1 <= len(name) <= 60:
        errors.append("اكتب اسم المنتج (لحد 60 حرف).")
    category = f.get("category", "")
    if category not in ("men", "women"):
        errors.append("اختار القسم: رجالي أو حريمي.")
    description = f.get("description", "").strip()
    if not 1 <= len(description) <= 200:
        errors.append("اكتب وصف قصير (لحد 200 حرف).")
    full_description = f.get("full_description", "").strip()
    if len(full_description) > 1500:
        errors.append("الوصف الكامل أطول من 1500 حرف.")

    prices = {}
    for size in store.SIZES:
        raw = f.get(f"price_{size}", "").strip()
        if raw.isdigit() and 1 <= int(raw) <= 100000:
            prices[size] = int(raw)
        else:
            prices[size] = raw
            errors.append(f"سعر {size}ml لازم يكون رقم صحيح من 1 لـ 100000.")

    if existing:
        slug = existing["slug"]  # never changes, so public links and images stay valid
    else:
        slug = f.get("slug", "").strip().lower() or re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
        if not store.SLUG_RE.match(slug or "") or len(slug) > 60:
            errors.append("الرابط (slug) لازم يكون حروف إنجليزي صغيرة وأرقام وشرطات، مثال: new-perfume")
        elif any(item.get("slug") == slug for item in store.load_raw()):
            errors.append("الرابط ده مستخدم قبل كده. غيّره.")

    image = None
    upload = request.files.get("image")
    if upload and upload.filename:
        image = process_image(upload.read())
        if image is None:
            errors.append("الصورة لازم تكون JPG أو PNG أو WebP سليمة.")

    notes = [n.strip()[:40] for n in f.get("notes", "").split(",") if n.strip()][:12]
    product = {
        "slug": slug, "name": name, "category": category,
        "new": f.get("new") == "on", "featured": f.get("featured") == "on",
        "published": f.get("published") == "on",
        "description": description, "full_description": full_description,
        "notes": notes, "prices": prices,
    }
    return product, errors, image


def _form_page(product, editing):
    current = store.product_image(product["slug"]) if editing else (None, False)
    return render_template("admin/product_form.html", p=product, editing=editing,
                           current_image=current[0] if current[1] else None)


@admin_bp.route("/products/add", methods=["GET", "POST"])
@login_required
def add_product():
    if request.method == "POST":
        with store.locked():
            product, errors, image = parse_form()
            if not errors:
                items = store.load_raw()
                items.append(product)
                store.save_raw(items)
                if image:
                    store.save_upload(product["slug"], image)
                flash(f"تم إضافة {product['name']}.")
                return redirect(url_for("admin.products"))
        for e in errors:
            flash(e, "error")
        return _form_page(product, False)
    blank = {"name": "", "slug": "", "category": "men", "description": "", "full_description": "",
             "notes": [], "new": False, "featured": False, "published": True,
             "prices": {"30": "", "50": "", "100": ""}}
    return _form_page(blank, False)


@admin_bp.route("/products/edit/<slug>", methods=["GET", "POST"])
@login_required
def edit_product(slug):
    if not store.SLUG_RE.match(slug):
        abort(404)
    with store.locked():
        items = store.load_raw()
        index = next((i for i, p in enumerate(items) if p.get("slug") == slug), None)
        if index is None:
            abort(404)
        existing = store.normalize(items[index]) or {"slug": slug}
        if request.method == "POST":
            product, errors, image = parse_form(existing)
            if not errors:
                items[index] = product
                store.save_raw(items)
                if image:
                    store.save_upload(slug, image)
                flash(f"تم حفظ تعديلات {product['name']}.")
                return redirect(url_for("admin.products"))
            for e in errors:
                flash(e, "error")
            return _form_page(product, True)
    return _form_page(existing, True)


@admin_bp.route("/products/<slug>/toggle", methods=["POST"])
@login_required
def toggle_product(slug):
    if not store.SLUG_RE.match(slug):
        abort(404)
    with store.locked():
        items = store.load_raw()
        item = next((p for p in items if p.get("slug") == slug), None)
        if item is None:
            abort(404)
        item["published"] = not bool(item.get("published", True))
        store.save_raw(items)
    flash("تم نشر المنتج." if item["published"] else "تم إخفاء المنتج من الموقع.")
    return redirect(request.referrer if _same_site(request.referrer) else url_for("admin.products"))


def _same_site(url):
    return bool(url) and url.startswith(request.host_url) and "/admin" in url


@admin_bp.route("/products/<slug>/delete", methods=["POST"])
@login_required
def delete_product(slug):
    if not store.SLUG_RE.match(slug):
        abort(404)
    with store.locked():
        items = store.load_raw()
        kept = [p for p in items if p.get("slug") != slug]
        if len(kept) == len(items):
            abort(404)
        store.save_raw(kept)
        store.delete_uploads(slug)
    flash("تم حذف المنتج.")
    return redirect(url_for("admin.products"))


# ------------------------------------------------------------------ settings
@admin_bp.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    current = store.get_settings()
    if request.method == "POST":
        number = re.sub(r"\D", "", request.form.get("whatsapp_number", ""))
        handle = request.form.get("instagram_handle", "").strip().lstrip("@")
        announcement = request.form.get("announcement", "").strip()
        errors = []
        if not 8 <= len(number) <= 15:
            errors.append("رقم الواتساب لازم يكون بالصيغة الدولية، أرقام بس، مثال: 201001234567")
        if not re.fullmatch(r"[A-Za-z0-9._]{1,30}", handle):
            errors.append("يوزر الإنستجرام غير صالح.")
        if not 1 <= len(announcement) <= 80:
            errors.append("نص الشريط العلوي لازم يكون من 1 لـ 80 حرف.")
        if errors:
            for e in errors:
                flash(e, "error")
            current = {"whatsapp_number": number, "instagram_handle": handle, "announcement": announcement}
        else:
            with store.locked():
                store.save_settings({"whatsapp_number": number, "instagram_handle": handle,
                                     "announcement": announcement})
            flash("تم حفظ الإعدادات.")
            return redirect(url_for("admin.settings"))
    return render_template("admin/settings.html", s=current, env_password=store.password_from_env())


@admin_bp.route("/settings/password", methods=["POST"])
@login_required
def change_password():
    if store.password_from_env():
        flash("الباسورد متحدد من متغير البيئة ISYE_ADMIN_PASSWORD_HASH. غيّره من الاستضافة.", "error")
    elif not store.verify_password(request.form.get("current", "")):
        flash("كلمة المرور الحالية غلط.", "error")
    elif len(request.form.get("new", "")) < 10:
        flash("كلمة المرور الجديدة لازم تكون 10 حروف على الأقل.", "error")
    elif request.form.get("new") != request.form.get("confirm"):
        flash("تأكيد كلمة المرور مش مطابق.", "error")
    else:
        with store.locked():
            store.set_password(request.form["new"])
        session.clear()
        session.permanent = True
        session["admin"] = True
        flash("تم تغيير كلمة المرور.")
    return redirect(url_for("admin.settings"))

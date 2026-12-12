"""ISYE Premium Perfume - Flask catalog website (no database, no cart)."""
import os
import re
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import quote

from flask import (Flask, abort, jsonify, render_template, request,
                   send_from_directory, url_for)

import config
import store

BASE_DIR = Path(__file__).resolve().parent
SLUG_PATTERN = store.SLUG_RE

app = Flask(__name__)
app.config.update(
    SECRET_KEY=store.get_secret_key(),
    MAX_CONTENT_LENGTH=config.MAX_UPLOAD_MB * 1024 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("ISYE_SECURE_COOKIES") == "1",
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
)
if os.environ.get("ISYE_BEHIND_PROXY") == "1":
    from werkzeug.middleware.proxy_fix import ProxyFix
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

from admin import admin_bp  # noqa: E402  (needs app config above)
app.register_blueprint(admin_bp)


# --------------------------------------------------------------------------- helpers
def find_image(stem):
    """Static brand assets (logo, hero): static/images/<stem>.(jpg|jpeg|png|webp)."""
    for ext in ("jpg", "jpeg", "png", "webp"):
        if (BASE_DIR / "static" / "images" / f"{stem}.{ext}").is_file():
            return f"images/{stem}.{ext}"
    return None


def build_message(name, size, price):
    return (
        "Hello ISYE! I would like to order:\n\n"
        f"Perfume: {name}\n"
        f"Size: {size}ml\n"
        f"Price: {config.CURRENCY} {price}\n\n"
        "Please confirm availability."
    )


def whatsapp_url(text, number=None):
    number = number or store.get_settings()["whatsapp_number"]
    return f"https://wa.me/{number}?text={quote(text, safe='')}"


@app.context_processor
def inject_globals():
    settings = store.get_settings()
    number = settings["whatsapp_number"]
    handle = settings["instagram_handle"]
    return {
        "brand": config.BRAND_NAME,
        "slogan": config.SLOGAN,
        "currency": config.CURRENCY,
        "announcement": settings["announcement"],
        "instagram_handle": handle,
        "instagram_url": f"https://www.instagram.com/{handle}/",
        "whatsapp_number": number,
        "logo": find_image("logo"),
        "year": datetime.now().year,
        "wa": whatsapp_url,
        "general_wa_link": whatsapp_url("Hello ISYE! I have a question about your perfumes.", number),
        "custom_wa_link": whatsapp_url(
            "Hello ISYE! I'm interested in a custom perfume mix. Could you tell me more?", number
        ),
    }


# --------------------------------------------------------------------------- public routes
# Every public route reads published products only; hidden products do not exist for visitors.
@app.route("/")
def index():
    products = store.get_products()
    return render_template(
        "index.html",
        featured=[p for p in products if p["featured"]],
        men=[p for p in products if p["category"] == "men"],
        women=[p for p in products if p["category"] == "women"],
        hero_image=find_image("hero"),
    )


@app.route("/men")
def men():
    products = [p for p in store.get_products() if p["category"] == "men"]
    return render_template("men.html", products=products, active="men")


@app.route("/women")
def women():
    products = [p for p in store.get_products() if p["category"] == "women"]
    return render_template("women.html", products=products, active="women")


@app.route("/product/<slug>")
def product(slug):
    if not SLUG_PATTERN.match(slug):
        abort(404)
    products = store.get_products()
    item = next((p for p in products if p["slug"] == slug), None)
    if item is None:
        abort(404)
    related = [p for p in products if p["category"] == item["category"] and p["slug"] != slug][:4]
    number = store.get_settings()["whatsapp_number"]
    default_message = build_message(item["name"], "30", item["prices"]["30"])
    return render_template(
        "product.html",
        p=item,
        related=related,
        default_buy_link=whatsapp_url(default_message, number),
        product_json={
            "name": item["name"],
            "prices": item["prices"],
            "currency": config.CURRENCY,
            "whatsappNumber": number,
        },
    )


def _public_json(p):
    return {k: p[k] for k in ("slug", "name", "category", "new", "description",
                              "full_description", "notes", "prices", "image_url")}


@app.route("/api/products")
def api_products():
    return jsonify([_public_json(p) for p in store.get_products()])


@app.route("/api/products/<slug>")
def api_product(slug):
    if not SLUG_PATTERN.match(slug):
        abort(404)
    item = next((p for p in store.get_products() if p["slug"] == slug), None)
    if item is None:
        abort(404)
    return jsonify(_public_json(item))


@app.route("/media/<path:filename>")
def media(filename):
    """Product images uploaded from the dashboard (stored in the data directory)."""
    if not re.fullmatch(r"[a-z0-9-]+\.(webp|jpg|jpeg|png)", filename):
        abort(404)
    return send_from_directory(store.UPLOAD_DIR, filename, max_age=60 * 60 * 24 * 30)


@app.errorhandler(413)
def too_large(_error):
    return f"File is too large (max {config.MAX_UPLOAD_MB} MB).", 413


@app.errorhandler(404)
def not_found(_error):
    return render_template("404.html"), 404


if __name__ == "__main__":
    if store.get_settings()["whatsapp_number"] == config.PLACEHOLDER_NUMBER:
        print("\n  !! WhatsApp number is still the placeholder. Set it in /admin/settings\n")
    if not store.get_password_hash():
        print("  !! No admin password yet. Run:  python manage.py set-password\n")
    app.run(debug=True)

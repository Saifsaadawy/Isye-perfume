"""
ISYE Premium Perfume - startup settings.

Day-to-day settings (WhatsApp number, Instagram, announcement bar) are edited in the
dashboard at /admin/settings. The values below are only the defaults used until you
save them there.

Environment variables (all optional, see README):
  ISYE_DATA_DIR              folder for products.json, uploads, settings, admin password.
                             Point it at a persistent disk on your host.
  ISYE_ADMIN_PASSWORD_HASH   admin password hash (create with: python manage.py hash)
  ISYE_SECRET_KEY            long random string that signs login cookies
  ISYE_WHATSAPP_NUMBER       default WhatsApp number, digits only
  ISYE_SECURE_COOKIES=1      send the login cookie over HTTPS only (use in production)
  ISYE_BEHIND_PROXY=1        trust X-Forwarded-* headers (Render, Railway, nginx)
"""
import os
import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = os.environ.get("ISYE_DATA_DIR", str(BASE_DIR / "data"))

# Default WhatsApp number: international format, digits only (Egypt: 201001234567).
_PLACEHOLDER_NUMBER = "201000000000"
WHATSAPP_NUMBER = re.sub(r"\D", "", os.environ.get("ISYE_WHATSAPP_NUMBER", _PLACEHOLDER_NUMBER))
PLACEHOLDER_NUMBER = _PLACEHOLDER_NUMBER

BRAND_NAME = "ISYE Premium Perfume"
SLOGAN = "MORE THAN A SCENT... IT'S YOU."
INSTAGRAM_HANDLE = "ISYE_PERFUME11"
ANNOUNCEMENT = "DISCOVER YOUR SIGNATURE SCENT"
CURRENCY = "EGP"
MAX_UPLOAD_MB = 6

# ISYE Premium Perfume - catalog website + admin dashboard

Flask + Jinja2 + HTML/CSS + vanilla JS. No database, cart, checkout or customer accounts.
"Buy Now" opens WhatsApp with a pre-filled message (perfume, size, price).

## Run locally

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate      macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python manage.py set-password      # create the admin password (once)
python app.py
```
Site: http://127.0.0.1:5000  -  Dashboard: http://127.0.0.1:5000/admin/login

## Admin dashboard

| Page | Purpose |
|---|---|
| `/admin/login` | Login (rate limited: 5 wrong passwords = 5 min lock) |
| `/admin` | Real stats: total, published, hidden, men, women, NEW |
| `/admin/products` | Search + category/status filters, edit, hide/publish, delete (with confirm) |
| `/admin/products/add` | New product: names, descriptions, notes, prices, image, NEW, published |
| `/admin/products/edit/<slug>` | Edit everything (the slug stays fixed so links keep working) |
| `/admin/settings` | WhatsApp number, Instagram handle, announcement bar, change password |

Uploaded images are validated with Pillow, resized (max 1200x1500) and saved as WebP, which also keeps the site fast.

## How the dashboard and the website share data

Both use one data layer, `store.py`, reading and writing `data/products.json` (plus `settings.json`
and `uploads/` in the same folder). The public routes only ever read **published** products, so a
hidden or deleted product returns 404 on its direct URL and disappears from every list, the home
page, and `/api/products`. The file is read on each request: changes show up immediately and survive restarts.
Writes are atomic (temp file + replace), guarded by a lock, and keep `products.json.bak` as a backup.

## Admin credentials and secrets

- **Password:** never stored in code. Locally run `python manage.py set-password` (saves a hash in `data/admin.json`).
  On a host run `python manage.py hash` and put the output in the env var `ISYE_ADMIN_PASSWORD_HASH`.
- **Secret key:** generated automatically and saved in `data/secret_key`, or set `ISYE_SECRET_KEY` yourself.
- In production also set `ISYE_SECURE_COOKIES=1` (HTTPS only) and, behind a proxy, `ISYE_BEHIND_PROXY=1`.
- Security in place: password hashing, signed sessions (8 h), CSRF token on every POST, server-side validation of
  every field and upload, login rate limiting, noindex + no-cache headers on admin pages.

## WhatsApp number

Set it in `/admin/settings` (international format, digits only, e.g. `201001234567`).
Until you do, a placeholder is used and the terminal warns you.

## Images

Add or replace product photos in the dashboard. You can still drop `logo.png` and `hero.jpg` into
`static/images/` for the brand logo and hero image. Missing product photos show a neutral placeholder.

## Deploy (important: persistent storage)

Product edits and uploads are files, so the host must keep them between restarts and deploys.
Use a host with a **persistent disk** and point `ISYE_DATA_DIR` at it.

- **Render:** add a Disk (paid plan) mounted at `/var/data`. Env vars: `ISYE_DATA_DIR=/var/data`,
  `ISYE_ADMIN_PASSWORD_HASH`, `ISYE_SECURE_COOKIES=1`, `ISYE_BEHIND_PROXY=1`.
  Build: `pip install -r requirements.txt`  Start: `gunicorn app:app`.
  Without a disk, dashboard changes are lost on every redeploy.
- **PythonAnywhere / VPS:** the filesystem persists, so no extra setup. Run `python manage.py set-password` once.
- On first start with an empty `ISYE_DATA_DIR`, the bundled catalog (`data/products.json`) is copied in automatically.
- Back up the data directory regularly (it holds products, images, settings).
- Rate limiting is in memory per process; with several gunicorn workers use `--workers 1` or put limits at the proxy.

## Layout

```
app.py          public routes, media route, read-only /api/products
admin.py        dashboard routes, auth, validation, image processing
store.py        shared data layer (products, settings, credentials, uploads)
config.py       defaults + environment variables
manage.py       set-password / hash
data/           products.json (bundled catalog), uploads/, settings.json, admin.json
templates/      public pages + admin/ (Arabic, RTL)
static/         css, js, images
```

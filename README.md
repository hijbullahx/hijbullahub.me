# hijbullah.me — Portfolio & Research Website

Personal portfolio, project case studies, publications & experiments archive, and built-in customization dashboard for **Md. Taher Bin Omar Hijbullah** (`Software Developer · Python & Django`).

## Tech Stack

- **Backend:** Python 3.11+ · Django 5 · Django Templates (SSR)
- **Database:** MySQL (cPanel production) / SQLite (local development via `USE_SQLITE=True`)
- **Styling & Assets:** Compiled Tailwind CSS v3.4 (standalone CLI — no Node.js required), self-hosted Inter & JetBrains Mono WOFF2 fonts, WhiteNoise (`CompressedManifestStaticFilesStorage`)
- **Admin Dashboard:** Split per-section CMS at `/dashboard/` with Django `ModelForm`s, live appearance/copy/email customization, drag-reorder (self-hosted `Sortable.min.js`), and sandboxed IMAP inbox
- **Security & Privacy:** CSP-safe templates, `nh3`-sanitized sandboxed email preview, rate limiting + honeypots, `X-Frame-Options: DENY`, HSTS, daily-salted SHA-256 hashed analytics (zero raw IPs, zero third-party trackers)

## Repository Layout

```text
.
├── backend/
│   ├── apps/                # Domain apps (core, hero, about, projects, research, ai_lab, etc.)
│   ├── config/              # settings.py, urls.py, wsgi.py
│   ├── static/
│   │   ├── src/site.css     # Tailwind input + design tokens
│   │   ├── css/site.css     # Compiled minified CSS (committed)
│   │   ├── fonts/           # Self-hosted Inter & JetBrains Mono WOFF2
│   │   ├── images/          # favicon.svg, og-default.png
│   │   ├── js/main.js       # Theme, mobile menu, filters, clipboard
│   │   └── vendor/          # Self-hosted Sortable.min.js
│   ├── templates/           # Public pages, reusable components/, dashboard/, 404/500
│   ├── .env.example         # Environment variable template
│   ├── manage.py
│   ├── requirements.txt
│   └── tailwind.config.js
├── build_css.sh             # Rebuilds backend/static/css/site.css (Linux/macOS)
├── build_css.bat            # Rebuilds backend/static/css/site.css (Windows)
├── deploy.sh                # cPanel deployment script (pull, migrate, collectstatic, restart)
└── passenger_wsgi.py        # cPanel Passenger WSGI entrypoint
```

## Local Development Setup

1. **Create and activate a virtual environment** (on NTFS drives under Linux, use `--copies`):
   ```bash
   python3 -m venv --copies venv
   source venv/bin/activate
   pip install -r backend/requirements.txt
   ```
2. **Create `backend/.env`** from `backend/.env.example`:
   ```bash
   cp backend/.env.example backend/.env
   ```
   For local work, set `DEBUG=True`, `USE_SQLITE=True`, and a local `SECRET_KEY`.
3. **Run migrations, seed editable defaults, and start the dev server:**
   ```bash
   cd backend
   python manage.py migrate
   python manage.py seed_site_content
   python manage.py createsuperuser
   python manage.py runserver
   ```
   - Public site: `http://127.0.0.1:8000/`
   - Admin dashboard: `http://127.0.0.1:8000/dashboard/`

## Rebuilding CSS (Tailwind Standalone CLI)

No Node.js or npm is needed. Download the Tailwind v3.4 standalone binary into `tools/tailwindcss` (gitignored) and run:

```bash
./build_css.sh
```

This compiles `backend/static/src/site.css` into the minified `backend/static/css/site.css`.

## Running Checks & Tests

```bash
source venv/bin/activate
cd backend
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

## Production Deployment (cPanel / Passenger + MySQL)

1. Configure production environment variables in `backend/.env` (see `backend/.env.example`: `DEBUG=False`, strong `SECRET_KEY`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `DB_ENGINE=mysql`, MySQL credentials, and SMTP/IMAP settings).
2. Always back up the production MySQL database before applying migrations.
3. Run the root deploy script on the server:
   ```bash
   ./deploy.sh
   ```
   It pulls `main`, activates the server virtualenv, runs `manage.py migrate --noinput`, runs `manage.py collectstatic --noinput` (building hashed + gzip/brotli WhiteNoise assets), and restarts Passenger (`tmp/restart.txt`).

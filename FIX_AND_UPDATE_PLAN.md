# Fix & Update Plan — hijbullah.me

> **For the implementing agent.** Work top to bottom. Each task has: the file(s), the problem, the fix, and a "Done when" check.
> Do **one task per commit**, run the tests after every task, and do not start the redesign (`REDESIGN_PLAN.md`) until **Phase 0 and Phase 1** are merged.
>
> Audit date: 2026-12-27 · Branch audited: `main` @ `95c86c8`
> Stack in production: Django 5 server-rendered templates + Tailwind (CDN) on cPanel/Passenger with MySQL (`deploy.sh`). The React/Vite frontend described in `README.md` **no longer exists**.

## How to run and verify

```bash
cd backend
../venv/Scripts/python.exe manage.py check
../venv/Scripts/python.exe manage.py makemigrations --check --dry-run
USE_SQLITE=True DEBUG=True ../venv/Scripts/python.exe manage.py test
```

Baseline at audit time: `check` is clean, there are no missing migrations, and all 42 tests in `apps/core/tests_security.py` pass.
**Rule:** every fix in Phase 0 and Phase 1 gets a regression test, in a new `apps/core/tests_regressions.py` or in the app's own `tests.py`.

---

## Phase 0: Critical security and privacy (do first, same day)

These were **confirmed by running them** against a throwaway database, not just by reading the code.

### P0-1. Public API leaks visitors' emails, phones and messages ✅ (2026-12-27)
- **Files:** `backend/apps/projects/views.py` (`ProjectAcquisitionViewSet`), `backend/apps/research/views.py` (`ResearchContributionViewSet`), `backend/config/api_router.py`
- **Problem:** both viewsets use `IsAdminOrReadOnly` for every action except `create`, so `GET /api/project-acquisitions/` and `GET /api/research-contributions/` return every inquirer's email, phone and message to anyone. `research-contributions` is also in `_CACHED_BASENAMES`.
- **Fix:** `create` stays `AllowAny` (or is removed, see P0-5). Every other action uses `permissions.IsAdminUser()`. Remove `research-contributions` and `contact` from `_CACHED_BASENAMES`.
- **Done when:** an anonymous GET on both endpoints returns 401/403, and a test covers it.

### P0-2. Stored XSS in the dashboard inbox (admin account takeover) ✅ (2026-12-27)
- **File:** `backend/templates/dashboard/dashboard.html` (around line 3540: `htmlContainer.innerHTML = msg.html_body;`)
- **Problem:** the HTML body of any email received at info@hijbullah.me is injected into the logged-in admin page. A mail containing `<img src=x onerror=...>` runs JavaScript with the admin's session. That script can send mail, delete content and read the CSRF token.
- **Fix:** render the body in a sandboxed iframe: `<iframe sandbox="" referrerpolicy="no-referrer" srcdoc="...">`, with **no** `allow-scripts` and **no** `allow-same-origin`. Set it through `iframe.srcdoc = msg.html_body`. As a second layer, sanitize on the server in `apps/core/imap_utils.py` with `nh3` (add it to `requirements.txt`): strip scripts, event handlers and `javascript:` URLs. Also block remote images by default to stop tracking pixels.
- **Done when:** an email body of `<img src=x onerror="alert(1)">` shows no alert, and normal HTML emails still display.

### P0-3. Public forms are an open HTML-email relay (phishing from your domain) ✅ (2026-12-27)
- **Files:** `backend/apps/core/email_utils.py` (`send_transmission_acknowledgment`, `send_hire_acknowledgment`, `send_acquisition_acknowledgment`, `send_research_acknowledgment`, `send_feedback_acknowledgment`, plus `work_details` in `send_proposal_custom_reply`)
- **Problem:** visitor input (`name`, `subject`, `message`, `work_details`, `comment`, `duration`) is inserted into HTML emails **without escaping**. The email is sent to **whatever address the visitor types**. Anyone can make info@hijbullah.me send a branded HTML email with their own links to any victim, which damages the domain's mail reputation. (Confirmed: an `<a href=...>` placed in the name field arrives as a live link.)
- **Fix:**
  1. `html.escape()` every user-supplied value before it goes into any HTML template string. Better still, move the email HTML into Django templates under `templates/emails/`, where autoescaping is on, and render them with `render_to_string`.
  2. The **acknowledgment email to the visitor must not echo the visitor's message back.** Send a short text ("Thanks, I received your message and will reply soon"). For now this text has a default in code. During the redesign it becomes editable from `/dashboard/emails/` (see `REDESIGN_PLAN.md` §6A); it still must not include the visitor's message.
  3. Add spam protection (P0-4) so the relay can't be used in bulk.
- **Done when:** a test submits `<a href="https://evil">x</a>` as the name and message, and the outgoing HTML contains it only escaped.

### P0-4. No rate limiting, honeypot or validation on public forms ✅ (2026-12-27)
- **Files:** `backend/apps/core/page_views.py` (all `submit_*` views), `backend/apps/core/views.py` (`record_visit`), `backend/templates/dashboard/login.html` and `dashboard_login_view`
- **Problem:** every POST creates DB rows and sends **two SMTP emails** with no limit. The login has no brute-force protection.
- **Fix:**
  - Add a small cache-based throttle helper in `apps/core/throttle.py`, keyed by IP and action, for example 5 submissions per 10 minutes per form, and use it in each `submit_*` view. The cache is `LocMemCache`, which is per process. That is acceptable on Passenger with one process; if more workers are used, switch `CACHES` to `FileBasedCache` or the database cache.
  - Add a hidden honeypot field (for example `website`) to every public form. If it is filled, silently pretend success.
  - Validate emails with `django.core.validators.validate_email`. Cap lengths to the model `max_length`.
  - Login: allow at most 5 failed attempts per IP+username per 15 minutes, using the same helper or `django-axes`.
- **Done when:** the 6th submit in a burst is rejected with a friendly message and sends no email, and tests cover both the honeypot and the throttle.

### P0-5. Reviews can be published by anyone, with fake admin replies ✅ (2026-12-27)
- **Files:** `backend/apps/contact/serializers.py` (`FeedbackSerializer`), `backend/apps/contact/views.py`, `backend/apps/core/page_views.py` (`submit_feedback_view`), `backend/apps/contact/models.py`
- **Problem:**
  - `POST /api/feedback/` accepts `is_visible`, `admin_reply` and `display_order` from the public. (Confirmed: the review went live with a fake "admin reply".)
  - The HTML form creates feedback with `is_visible=True`, so spam appears on the homepage immediately.
  - The public `GET /api/feedback/` returns reviewers' **email** addresses.
- **Fix:** default `Feedback.is_visible=False` (needs a migration), and set `is_visible=False` in `submit_feedback_view`, so the admin approves each review in the dashboard. In the serializer, make `is_visible`, `admin_reply` and `display_order` read-only and exclude `email` from public output. Apply the same treatment to `ContactSerializer` and `HireRequestSerializer`: `admin_reply`, `replied_at`, `is_read` and `status` become read-only.
- **Done when:** a new review is hidden until approved, and the public API exposes no emails and allows no privileged fields.

### P0-6. Decide on the legacy REST API ✅ (2026-12-27)
- **Files:** `backend/config/api_router.py`, `backend/config/urls.py`
- **Problem:** the DRF API was built for the deleted React frontend. Today only `/api/analytics/visit/` is used, by `base.html`. Everything else is extra attack surface: JWT login at `/api/token/`, the public `profiles` list, and `EducationViewSet` with `IsAuthenticatedOrReadOnly`, which lets any logged-in non-staff user write.
- **Fix (recommended):** remove the router and the JWT URLs, keeping only `api/analytics/visit/`, `api/analytics/summary/` and `health/`. If an API is still wanted, make it **read-only** (`ReadOnlyModelViewSet`) and delete the public `create` endpoints, because the HTML forms already cover them.
- **Done when:** `/api/` only serves what the site uses, and the tests are updated.

### P0-7. Production security headers ✅ (2026-12-27)
- **File:** `backend/config/settings.py`
- **Fix:** when `DEBUG` is off, set:
  - `SECURE_SSL_REDIRECT=True`, after confirming that cPanel sends `X-Forwarded-Proto`
  - `SECURE_HSTS_SECONDS=31536000` (start with 3600 for a week) and `SECURE_HSTS_INCLUDE_SUBDOMAINS=True`
  - `X_FRAME_OPTIONS="DENY"`, `SECURE_REFERRER_POLICY="strict-origin-when-cross-origin"`
  - `CSRF_COOKIE_HTTPONLY=False` (leave as is, because the dashboard JS reads it)
- **Done when:** `manage.py check --deploy` shows no warnings. It currently shows W004, W008 and W019.

### P0-8. Logout should be POST; login should not strip passwords ✅ (2026-12-27)
- **File:** `backend/apps/core/dashboard_views.py`
- **Fix:** add `@require_POST` to `dashboard_logout_view` and change the dashboard logout link into a small form. In `dashboard_login_view`, do **not** `.strip()` the password, because legitimate passwords can contain spaces. Honor a safe `next` with `url_has_allowed_host_and_scheme`.

---

## Phase 1: Correctness bugs (wrong behavior users can see)

| # | File | Bug | Fix |
|---|------|-----|-----|
| P1-1 ✅ (2026-12-27) | `apps/core/email_utils.py` | **Admin never receives hire alerts when "work scope" has several lines.** The subject `[New Client Proposal] {work_details} from {name}` contains a newline, so Django raises `BadHeaderError` and the error is swallowed. (Confirmed.) Any subject built from user input has the same risk. | Build subjects only from single-line, truncated values: `" ".join(s.split())[:80]`. Never put `work_details` in a subject. |
| P1-2 ✅ (2026-12-27) | `apps/core/dashboard_views.py` `dashboard_reply_hire_view` | The default reply subject is `Re: Engagement Proposal - {full work_details}`, which can be a whole paragraph. | `Re: Your project inquiry` plus the first 60 characters, on one line. |
| P1-3 ✅ (2026-12-27) | `templates/research.html` (line ~55), `templates/home.html` (line ~406) | **Inaccurate claim:** every `published` research item is labelled "IEEE • PECCII 2026 • Published", or "IEEE • Published" on the homepage. Your ICEFronT 2026 paper would be mislabelled the moment you add it. | Add the model fields `venue`, `year`, `doi`, `publication_type` (journal/conference/preprint/presented) and render the badge from data. Details are in `REDESIGN_PLAN.md` §5.3. |
| P1-4 ✅ (2026-12-28) | `templates/home.html`, `templates/ai_lab.html` | Metrics always get a "%" suffix (`{{ model.accuracy }}%`). A value stored as `0.933` shows as "0.933%". `{% if model.accuracy %}` also hides a real `0`. | Store metrics as 0–100, validate them on save, use `{% if model.accuracy is not None %}`, and format with `floatformat:1`. |
| P1-5 ✅ (2026-12-28) | `templates/home.html` | Stats show "8 +" and "4 +". The "+" makes exact numbers look inflated, and "Core Technologies" just counts skill rows. | Show exact numbers without "+", and only meaningful stats (see the redesign). |
| P1-6 ✅ (2026-12-28) | `templates/home.html` skills | Shows "1 items". | `{{ n }} item{{ n|pluralize }}`, or remove the count. |
| P1-7 ✅ (2026-12-29) | `templates/home.html` education modal | Uses `{{ edu.description }}`, but the `Education` model has no `description` field, so the block never renders. | Add the field (with a migration) or remove the block. |
| P1-8 ✅ (2026-12-29) | `apps/core/page_views.py` `submit_hire_request_view` | The hire form on `/contact/` always redirects to `/`, so the user lands somewhere unexpected. | Redirect to a safe `next` value posted by the form, falling back to the referring page. |
| P1-9 ✅ (2026-12-29) | `apps/core/page_views.py` hire | `rate_type` is not validated against the choices. Currency is hardcoded as `$` in emails and the dashboard. | Validate against `HireRequest.RATE_TYPE_CHOICES`. Add a `currency` field (USD/BDT), or make budget a free-text "Budget (optional)" field. |
| P1-10 ✅ (2026-12-29) | `apps/core/dashboard_views.py` add/edit views | Status values are never checked against the choices. A duplicate skill name raises `IntegrityError`, which returns a 500. Skill `level` is not clamped to 0–100. An invalid date string on education raises a 500. | Use Django `ModelForm`s for every dashboard create/edit. That removes about 60% of this file and gives validation for free. |
| P1-11 ✅ (2026-12-29) | `apps/core/dashboard_views.py` `dashboard_edit_project_view` | The tech stack cannot be cleared, because an empty string is ignored. The add view ignores the tech stack completely. | Handle an empty value as "clear", and support tags on add. |
| P1-12 ✅ (2026-12-29) | `templates/dashboard/dashboard.html` (lines 95, 549, 570, 926, 2294, 3776) | The UI says images must be "≤ 100 KB" and blocks larger files in JS, but the backend allows 5 MB (`MAX_IMAGE_UPLOAD_SIZE`). | Choose one limit. Recommended: 2 MB, and **auto-resize on the server** with Pillow to a maximum width of 1600px, saved as WebP. Remove the "compress at tinyjpg" message. |
| P1-13 ✅ (2026-12-29) | `static/js/main.js` `initProjectFilters` | **Filter button bug:** the "All" button starts with `bg-teal-600 text-white dark:bg-teal-500 dark:text-slate-950`, but JS only removes `bg-teal-500 text-slate-950`, so "All" stays highlighted. The JS also adds dark-only classes in light mode. | Toggle a single `is-active` class and style it in CSS. |
| P1-14 ✅ (2026-12-29) | `templates/home.html` | `lg:w-88 lg:h-88` are not Tailwind classes, so the photo has no size at `lg`. | Use `lg:w-96 lg:h-96`, or the new design. |
| P1-15 ✅ (2026-12-29) | `apps/core/imap_utils.py` | The inbox search only filters the newest N messages fetched (the whole mailbox is never searched). Each message costs one IMAP round-trip. | Use IMAP `SEARCH OR FROM "x" SUBJECT "x"` on the server, then fetch headers for the results in **one** `UID FETCH` with a UID set. |
| P1-16 ✅ (2026-12-29) | `apps/core/imap_utils.py` `delete_inbox_message` | `expunge()` permanently deletes **every** message flagged `\Deleted`, including ones flagged in Webmail. | Use `UID EXPUNGE <uid>` when the server supports UIDPLUS, otherwise move the message to Trash. |
| P1-17 ✅ (2026-12-29) | `apps/core/imap_utils.py` line 392 | The docstring contains `\D`, which triggers a `SyntaxWarning: invalid escape sequence`. | Make it a raw string or escape the backslash. |
| P1-18 ✅ (2026-12-29) | `apps/core/dashboard_views.py` `dashboard_inbox_list_view` | `int(request.GET["limit"])` raises `ValueError`, which returns a 500. | Parse safely with a default. |
| P1-19 ✅ (2026-12-29) | `apps/core/dashboard_views.py` `dashboard_inbox_attachment_view` | The filename is inserted raw into `Content-Disposition`. | Use `FileResponse(..., as_attachment=True, filename=...)` or `django.utils.http.content_disposition_header`. |
| P1-20 ✅ (2026-12-29) | `apps/site_settings/models.py` | `click_sound` and `empty_click_sound` always use `RawMediaCloudinaryStorage()`, even when Cloudinary is off (it is off in production), so uploads fail with dummy credentials. The sound feature is also unused by the templates. | Remove the sound fields with a migration. |
| P1-21 ✅ (2026-12-29) | Dashboard | Project acquisition requests and research contribution requests are saved and emailed but **cannot be seen anywhere in the dashboard**. Achievements cannot be managed. AI Lab and Research items can be added and deleted but **not edited**. Project gallery images cannot be managed. | Either add these screens, or (recommended) **remove the "Acquire project" feature** (see the redesign) and add edit and achievement CRUD. |
| P1-22 ✅ (2026-12-29) | `config/settings.py` | `TIME_ZONE="UTC"`, so "today" in analytics resets at 6 AM Bangladesh time and the dates in emails are UTC. | `TIME_ZONE="Asia/Dhaka"`. **First** make sure the MySQL time zone tables are loaded on cPanel; otherwise `TruncDate` returns `NULL` and the charts go empty. If they can't be loaded, keep UTC and convert in Python. |

---

## Phase 2: Performance ("fast")

| # | Problem | Fix |
|---|---------|-----|
| P2-1 | **The Tailwind Play CDN** (`<script src="https://cdn.tailwindcss.com">`) runs in production. It is a large JS file that generates CSS in the browser on every page load. Tailwind itself marks it as not for production. This is the biggest speed problem. | Build CSS once with the **Tailwind standalone CLI**, which needs no Node, and commit `static/css/site.css`. See `REDESIGN_PLAN.md` §3. |
| P2-2 | Three Google font families with many weights (Inter, Plus Jakarta Sans, JetBrains Mono). | One sans family (Inter variable) and one mono family, self-hosted WOFF2 with `font-display: swap`, preloaded. |
| P2-3 | Every form submission sends **2 SMTP emails synchronously**, with a 20 s timeout each, so submitting can hang for seconds. | Send after the response with `transaction.on_commit` plus a daemon thread, or a tiny DB-backed queue plus a cron job (`manage.py send_queued_mail`). The cron route is the more reliable choice on cPanel. |
| P2-4 | `record_visit` makes a **blocking HTTP call to ip-api.com**, over plain HTTP, with a 1.2 s timeout, on every page view. | Store only the country from the `CF-IPCountry` header if Cloudflare is used. Otherwise resolve countries in a nightly batch command, or drop the city. |
| P2-5 | The context processor runs 4 queries on **every** request, including dashboard and API requests. | Cache it for 5 minutes and clear the cache on save with signals. |
| P2-6 | `project.images.first` in templates ignores the prefetch and costs one query per project. | Use `{% with project.images.all|first as img %}`, or add a `cover_image` property. |
| P2-7 | `/projects/` renders every project's modal HTML inline. | Give each project its own detail page `/projects/<slug>/` (the `slug` field already exists) and drop the modals. This also helps SEO. |
| P2-8 | Images are served at full size, without `width`/`height`, `srcset` or WebP. | Resize to WebP when uploading (P1-12), add width/height to stop layout shift, and keep `loading="lazy"` below the fold. |
| P2-9 | The dashboard is a single 3,785-line page that loads every model plus analytics on each visit, and pulls Sortable from jsDelivr. | Split it into separate pages per section (see the redesign). Self-host `Sortable.min.js` in `static/vendor/`. |
| P2-10 | Static files are not cache-busted (`main.css?v=5.1` is set by hand). | Use `whitenoise.storage.CompressedManifestStaticFilesStorage`, which hashes filenames, and remove the manual `?v=`. |

**Target:** Lighthouse mobile ≥ 95 for Performance, Accessibility, Best Practices and SEO on `/`, `/projects/` and `/research/`. LCP under 1.8 s and CLS under 0.05.

---

## Phase 3: Analytics privacy and accuracy

- `get_client_ip` trusts `X-Forwarded-For` blindly, so any visitor can spoof the IP. Trust only the right-most proxy-added value or `CF-Connecting-IP`.
- The private-IP check only covers `172.16.` and `172.31.`. Use `ipaddress.ip_address(ip).is_private`.
- **Do not store raw IPs.** Store `sha256(ip + daily_salt)[:16]` to count unique visitors. Add a short privacy note in the footer.
- Ignore bots (a user-agent check for `bot|crawl|spider|preview`), and do not count the same visitor and page more than once per 30 minutes. Today every reload counts as a visit, which inflates the numbers.
- Rename "clicks" and "telemetry" in the dashboard to **"page views"** and **"unique visitors"**.

---

## Phase 4: Clean-up and repo hygiene

- **Delete dead code:** `apps/blog/` (not in `INSTALLED_APPS`), `apps/users/` if the API is removed, `static/style.css`, `static/images/grid.svg`, the `.nav-robotic-*` and `.navbar-clean` CSS, and the `JAZZMIN_SETTINGS` custom links that point to removed sections. Consider removing Jazzmin altogether, since `/admin/` already redirects to `/dashboard/`.
- **Duplicates:** `deploy.sh` exists twice (root and `backend/`), and so does `passenger_wsgi.py`. Keep the root copies, which cPanel uses.
- **Stale deploy files:** `Procfile` and `railway.json` (Railway is no longer used) and `CNAME` (from GitHub Pages). Remove them if unused.
- **Docs:** `README.md`, `DASHBOARD_IMPLEMENTATION.md`, `backend/ADMIN_UPGRADE.md`, `DEPLOYMENT_HIJBULLAH.ME.md`, `DEPLOY_QUICKSTART.md`, `Deployment_Guide.md` and `docs/architecture.md` still describe React/Vercel/Railway. Replace them with **one** accurate `README.md` (stack, local setup, env vars, cPanel deploy, how to run tests) and delete the rest.
- `backend/.env.example` is tracked and contains another project's SMTP hostnames and `DEBUG=True`. Rewrite it with neutral placeholders (`EMAIL_HOST=mail.example.com`, `DEBUG=False`) and add every variable the code actually reads: `EMAIL_IMAP_PORT`, `EMAIL_LOCAL_HOSTNAME`, `DB_ENGINE`, `CSRF_TRUSTED_ORIGINS` and so on.
- `apps/core/email_utils.py` calls `load_dotenv(override=True)` and mutates the global `DNS_NAME` **on every send**, and `LAST_EMAIL_ERROR` is a global that is not thread-safe. Read settings once at startup, set `EMAIL_LOCAL_HOSTNAME` once, and return the error value from the function instead.
- `home_view` has a special `HEAD` branch that returns an empty 200. Remove it, because Django already handles HEAD.
- `round_favicon_view` writes a new PNG each time the hero is updated and never deletes the old ones. Delete older `favicon_{id}_*.png` files when it generates a new one.
- Add custom `404.html` and `500.html` templates.
- **Unify the job title** everywhere. It currently appears in five versions, listed in `REDESIGN_PLAN.md` §1. Store it in one place (`SiteSetting.job_title`) and use it in the site, the emails and the meta tags.

---

## Phase 5: Tests to add (minimum)

1. Anonymous access to every admin-only endpoint returns 401/403 (P0-1, P0-6).
2. Email HTML escapes hostile input, and no subject ever contains a newline (P0-3, P1-1).
3. The throttle and honeypot on each public form (P0-4).
4. A new feedback is hidden by default and its privileged fields are read-only (P0-5).
5. Inbox HTML is rendered sandboxed, by checking the template's iframe `sandbox` attribute, and the server sanitizer strips `onerror` (P0-2).
6. Dashboard ModelForms reject an invalid status, a duplicate skill and a bad date with a message, not a 500 (P1-10).
7. Smoke tests: `/`, `/projects/`, `/projects/<slug>/`, `/research/` and `/contact/` return 200 with an empty DB **and** with seeded data.

Add a GitHub Action (`.github/workflows/test.yml`) that runs `check`, `makemigrations --check` and `test` on every PR to `main`.

---

## Suggested commit order

```
P0-1 → P0-2 → P0-3 → P0-5 → P0-4 → P0-6 → P0-7 → P0-8
P1-1 … P1-22  (group small template fixes together)
P2-1 (Tailwind build) together with the redesign foundation
P3, P4, P5
```

Deploy after Phase 0 on its own, without waiting for the redesign.

# Progress Log — hijbullah.me

Last updated: 2026-12-28
Branch: `main` (local commits, not pushed yet)
Test status: 75 tests passing (`manage.py check` clean, `makemigrations --check --dry-run` clean)

---

## Completed Tasks

### Phase 0 — Critical Security & Privacy (All 8 Done ✅)

| Task | Date | Commit | Summary |
|------|------|--------|---------|
| `P0-1` ✅ | 2026-12-27 | `2144a7a` | Restricted `ProjectAcquisitionViewSet` and `ResearchContributionViewSet` reads to `IsAdminUser`; removed `research-contributions` and `contact` from `_CACHED_BASENAMES`. |
| `P0-2` ✅ | 2026-12-27 | `90216df` | Fixed stored XSS in dashboard inbox: switched to `<iframe sandbox="" referrerpolicy="no-referrer">` + `srcdoc`, added server-side `nh3` sanitizer (`sanitize_email_html`) blocking scripts, event handlers, `javascript:` URLs, and remote images. Added `nh3>=0.2.18` to `backend/requirements.txt`. |
| `P0-3` ✅ | 2026-12-27 | `a3459b1` | HTML-escaped all user/dynamic fields in outgoing emails (`email_utils.py`) and stopped echoing visitor messages/comments/work details in visitor acknowledgment emails. |
| `P0-4` ✅ | 2026-12-27 | `fcf985e` | Added cache-based rate limiting (`apps/core/throttle.py`), hidden `website` honeypot fields across all 7 public forms, `validate_email` + length caps on all 6 `submit_*` views, throttling on `record_visit`, and 5-failure login lockout on `dashboard_login_view`. |
| `P0-5` ✅ | 2026-12-27 | `59586f6` | Defaulted `Feedback.is_visible=False` (migration `contact/0010`), hid new HTML reviews until approved, hid `email` from public `FeedbackSerializer` output, and locked down privileged fields on `FeedbackSerializer`, `ContactSerializer`, and `HireRequestSerializer`. |
| `P0-6` ✅ | 2026-12-27 | `29ac2e5` | Removed legacy DRF router (`api/`) and JWT URLs (`api/token/`, `api/token/refresh/`) from `config/urls.py`; kept `/health/`, `/api/analytics/visit/`, and `/api/analytics/summary/`. |
| `P0-7` ✅ | 2026-12-27 | `93f12b7` | Set `X_FRAME_OPTIONS="DENY"`, `SECURE_REFERRER_POLICY="strict-origin-when-cross-origin"`, and production `SECURE_SSL_REDIRECT`, `SECURE_HSTS_SECONDS=3600`, `SECURE_HSTS_INCLUDE_SUBDOMAINS=True`, `SECURE_HSTS_PRELOAD=True`. `manage.py check --deploy` passes with 0 warnings. |
| `P0-8` ✅ | 2026-12-27 | `6d25d88` | Made `dashboard_logout_view` `POST`-only (converted both logout links in `dashboard.html` to CSRF POST forms), stopped stripping login passwords, and validated `next` redirects with `url_has_allowed_host_and_scheme`. |

### Phase 1 — Correctness Bugs (6 of 22 Done)

| Task | Date | Commit | Summary |
|------|------|--------|---------|
| `P1-1` ✅ | 2026-12-27 | `c9e6952` | Added single-line subject sanitization (`_clean_subject_part`) in `email_utils.py` and removed `work_details` from the hire admin alert subject to prevent `BadHeaderError`. |
| `P1-2` ✅ | 2026-12-27 | `605055e` | Shortened default hire-reply subject in `dashboard_reply_hire_view` to `Re: Your project inquiry - <first 60 single-line chars>`. |
| `P1-3` ✅ | 2026-12-27 | `b26936d` | Added `venue`, `year`, `doi`, `publication_type` to `Research` (migration `research/0005`), plus `badge_label` and `doi_url`; removed hardcoded `"IEEE"` badges from `home.html` and `research.html`. |
| `P1-4` ✅ | 2026-12-28 | `dc006e7` | Validated `AILab` metrics (`0–100`) on `clean()`/`save()` + field validators (migration `ai_lab/0003`); updated `home.html` and `ai_lab.html` to use `is not None` and `floatformat:1`. |
| `P1-5` ✅ | 2026-12-28 | `3c86358` | Removed `"+"` suffixes and `"Core Technologies"` skill-row counter from the homepage stats strip (`home.html`). |
| `P1-6` ✅ | 2026-12-28 | *(pending commit)* | Fixed `"1 items"` pluralization in `home.html` skills section using `item{{ group.list|length|pluralize }}`. |

---

## Pending Migrations to Run on Production (MySQL)

Back up production MySQL before deploying and running `manage.py migrate`:
1. `apps/contact/migrations/0010_alter_feedback_is_visible.py` — `AlterField` default only (no data modified).
2. `apps/research/migrations/0005_research_doi_research_publication_type_and_more.py` — 4 optional `AddField` columns (`doi`, `publication_type`, `venue`, `year`).
3. `apps/ai_lab/migrations/0003_alter_ailab_accuracy_alter_ailab_f1_score_and_more.py` — Metadata-only validator update.

Also run `pip install -r backend/requirements.txt` on production to install `nh3`.

---

## Next Up

- **Next task:** `P1-7` — Fix missing `Education.description` field (add field with migration or remove unused template block in `home.html`).
- **Remaining in Phase 1:** `P1-7` through `P1-22`.
- **After Phase 1:** Start `REDESIGN_PLAN.md` (`R-1` → `R-9`), then remaining Phase 2, Phase 3, Phase 4, and Phase 5.

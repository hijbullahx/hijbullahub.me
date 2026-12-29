# Progress Log — hijbullah.me

Last updated: 2026-12-29
Branch: `main` (synced with `dev` and pushed to `origin`)
Test status: 143 tests passing (`manage.py check` clean, `manage.py check --deploy` clean, `makemigrations --check --dry-run` clean)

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

### Phase 1 — Correctness Bugs (All 22 Done ✅)

| Task | Date | Commit | Summary |
|------|------|--------|---------|
| `P1-1` ✅ | 2026-12-27 | `c9e6952` | Added single-line subject sanitization (`_clean_subject_part`) in `email_utils.py` and removed `work_details` from the hire admin alert subject to prevent `BadHeaderError`. |
| `P1-2` ✅ | 2026-12-27 | `605055e` | Shortened default hire-reply subject in `dashboard_reply_hire_view` to `Re: Your project inquiry - <first 60 single-line chars>`. |
| `P1-3` ✅ | 2026-12-27 | `b26936d` | Added `venue`, `year`, `doi`, `publication_type` to `Research` (migration `research/0005`), plus `badge_label` and `doi_url`; removed hardcoded `"IEEE"` badges from `home.html` and `research.html`. |
| `P1-4` ✅ | 2026-12-28 | `dc006e7` | Validated `AILab` metrics (`0–100`) on `clean()`/`save()` + field validators (migration `ai_lab/0003`); updated `home.html` and `ai_lab.html` to use `is not None` and `floatformat:1`. |
| `P1-5` ✅ | 2026-12-28 | `3c86358` | Removed `"+"` suffixes and `"Core Technologies"` skill-row counter from the homepage stats strip (`home.html`). |
| `P1-6` ✅ | 2026-12-28 | `4b2d542` | Fixed `"1 items"` pluralization in `home.html` skills section using `item{{ group.list|length|pluralize }}`. |
| `P1-7` ✅ | 2026-12-29 | `e17a53b` | Added `Education.description` field (migration `education/0006`) so the education modal description block renders cleanly. |
| `P1-8` ✅ | 2026-12-29 | `a518524` | Added safe `next` / `HTTP_REFERER` redirect validation (`url_has_allowed_host_and_scheme`) on `submit_hire_request_view` and hidden `next` inputs in hire drawers. |
| `P1-9` ✅ | 2026-12-29 | `a518524` | Validated `rate_type` against `HireRequest.RATE_TYPE_CHOICES`; added `currency` (`USD`/`BDT`, migration `hire/0003`) and `formatted_rate` across hire forms, emails, and dashboard. |
| `P1-10` ✅ | 2026-12-29 | `f646bf1` | Added `apps/core/dashboard_forms.py` with Django `ModelForm`s for all dashboard create/edit views (choice checks, duplicate skill handling, 0–100 level validation, date validation, no 500s). |
| `P1-11` ✅ | 2026-12-29 | `f646bf1` | Enabled `tech_stack` tags on project creation and clearing tags when an empty string is submitted on edit. |
| `P1-12` ✅ | 2026-12-29 | `0a25ed5` | Unified image upload limit to `2 MB` across backend and dashboard JS; added server-side Pillow auto-resize (≤1600px wide) and WebP conversion (`optimize_uploaded_image`); removed 100 KB / TinyPNG prompts. |
| `P1-13` ✅ | 2026-12-29 | `52121de` | Replaced mismatched Tailwind class toggling in `initProjectFilters` with a single `.is-active` class styled in CSS for both light and dark themes. |
| `P1-14` ✅ | 2026-12-29 | `9a91c13` | Replaced invalid `lg:w-88 lg:h-88` classes with `lg:w-96 lg:h-96` on hero photo frame in `home.html`. |
| `P1-15` ✅ | 2026-12-29 | `3cbb0ab` | Upgraded `fetch_inbox_messages` to use server-side IMAP `UID SEARCH OR FROM/SUBJECT` and a single batch `UID FETCH` round-trip. |
| `P1-16` ✅ | 2026-12-29 | `3cbb0ab` | Replaced global `client.expunge()` with `UID EXPUNGE <uid>` (when `UIDPLUS` is advertised) or moving to Trash, preventing accidental purge of unrelated `\Deleted` messages. |
| `P1-17` ✅ | 2026-12-29 | `3cbb0ab` | Fixed `\D` `SyntaxWarning` in `imap_utils.py` docstring with a raw string. |
| `P1-18` ✅ | 2026-12-29 | `3cbb0ab` | Safely parsed `limit` query param in `dashboard_inbox_list_view` with default `25` and `1..50` clamp. |
| `P1-19` ✅ | 2026-12-29 | `3cbb0ab` | Replaced raw `Content-Disposition` string formatting in `dashboard_inbox_attachment_view` with `FileResponse(..., as_attachment=True, filename=...)`. |
| `P1-20` ✅ | 2026-12-29 | `a19ff09` | Removed unused sound fields and `RawMediaCloudinaryStorage` from `SiteSetting` (migration `site_settings/0007`) and serializer. |
| `P1-21` ✅ | 2026-12-29 | `5ea1b7f` | Added Edit support for AI Lab experiments and Research publications (including `venue`, `year`, `doi`, `publication_type`), plus full Achievements CRUD in the dashboard. |
| `P1-22` ✅ | 2026-12-29 | `5ea1b7f` | Set `TIME_ZONE="Asia/Dhaka"` (env-configurable) and switched daily/hourly analytics aggregation in `dashboard_view`, `analytics_summary`, and monthly email reports to Python `timezone.localtime()` so cPanel MySQL without loaded timezone tables never returns `NULL`. |

### Redesign (`REDESIGN_PLAN.md` §9)

| Step | Date | Status | Summary |
|------|------|--------|---------|
| `Step 1 — Foundation` | 2026-12-29 | ✅ Done | Compiled Tailwind v3.4 standalone build (`tailwind.config.js`, `static/src/site.css` → `static/css/site.css`, 9.5 KB gzip), self-hosted Inter & JetBrains Mono WOFF2 fonts, removed Tailwind CDN & `main.css`, rebuilt accessible `base.html` (system-preference theme default, WCAG AA tokens, skip link, SEO/OG/JSON-LD blocks, clean header/footer, no floating dock), and created all 9 partials in `templates/components/`. |
| `Step 2 — Models & Migrations` | 2026-12-29 | ✅ Done | Added §6 fields across `SiteSetting` (identity, validated PDF `cv_file`, social URLs, `og_image`, removed `social_links`), `Project` (`role`, `year`, `outcome`, `is_live`, updated status choices), `Research` (`authors` + `authors_list`), `AILab` (`verbose_name="Experiment"`, `dataset_url`), `Experience` (`start_date`, `end_date`, `location`, `employment_type`, `display_period`), and `Contact` (`inquiry_type`, `budget`, `timeline`), plus `/cv/` redirect and 3 idempotent reversible data migrations preserving all legacy records. |
| `Step 2b — Customization Layer (§6A)` | 2026-12-29 | ✅ Done | Created single-source `apps/core/defaults.py`, WCAG AA contrast validator & accent token resolver (`apps/core/colors.py`), models `SiteText`, `PageContent`, `HomeSection`, `NavItem`, `Highlight`, `InquiryType`, `EmailTemplate` + `SiteSetting` brand/appearance/email fields, `{% site_text %}` tag with runtime fallback, idempotent `manage.py seed_site_content` + data migration `core/0004`, cached `get_site_content_bundle()` with instant `post_save`/`post_delete` signal invalidation, and wired `base.html` to editable nav/brand/theme/accent/footer. |
| `Step 3 — Home Page (§5.1)` | 2026-12-29 | ✅ Done | Rewrote `home_view` and `home.html` against §6A customization models: dynamic `HomeSection` order/visibility/headings, auto-hiding empty list sections, two-column hero with explicit-size LCP photo preload & no typing/pulsing gimmicks, DB-computed Highlights strip without `"+"`, About + Currently bullets, Selected projects (`card_project.html`), Research citations (`publication_item.html` with XSS-safe bold owner name), grouped text Skills without level bars, unified newest-first Experience & Education timeline (`timeline_item.html`), approved-only Testimonials, and Contact CTA. |
| `Step 4 — Projects List & Detail (§5.2)` | 2026-12-29 | ✅ Done | Added `/projects/<slug>/` (`project_detail_view` + `project_detail.html`) with role/year/status/tags, Live/Code/Demo buttons, auto-hiding Problem/What I built/Architecture/Outcome blocks, screenshot gallery, Next project link, per-page OG tags, and JSON-LD `SoftwareSourceCode`/`CreativeWork`; rewrote `/projects/` with exact count, filter chips, live search, uniform `card_project.html` cards, and removed all inline & acquisition modals. |
| `Step 5 — Research & Experiments (§5.3)` | 2026-12-29 | ✅ Done | Rewrote `/research/` with academic citation publications (bold owner name in true author order, data-driven badges, DOI/PDF links, native `<details>` abstracts, `ScholarlyArticle` JSON-LD), Presented/Ongoing section, and merged compact `#experiments` table with `floatformat:1` metrics; added 301 permanent redirect `/ai-ml/` → `/research/#experiments`, removed `ai_lab.html` and all contribution/collaboration modals. |
| `Step 6 — Contact Page (§5.4)` | 2026-12-29 | ✅ Done | Rewrote `/contact/` with direct channels (copyable email, social links, active-only phone) and one unified form backed by editable `InquiryType` (with conditional plain-text `budget` & `timeline` fields), honeypot, rate limiting, and inline success state (`?sent=1`); wired `send_transmission_acknowledgment` to HTML-escaped `EmailTemplate` + unified `SiteSetting.job_title` email header/signature + notification toggles; removed Hire drawer. |
| `Step 7 — Dashboard Split (§5.5 & §6A)` | 2026-12-29 | ✅ Done | Replaced monolithic `dashboard.html` with standalone `dashboard/base_dashboard.html` (left sidebar, self-hosted `Sortable.min.js`, 2 MB upload validator, POST-only logout, "View on site ↗") and 14 focused per-section pages (Overview, Messages & IMAP Inbox with sandboxed `srcdoc` iframe, Profile, Projects + Gallery, Research, Experiments, Experience & Education, Skills, Achievements, Testimonials, Channels, Pages & Home Sections, Appearance with WCAG AA accent validation, and Emails); all forms return to their own section via validated `next` redirects and support "Reset to default". |
| `Step 8 — SEO, Sharing & A11y (§8 + P2-10)` | 2026-12-29 | ✅ Done | Added `/sitemap.xml` (`django.contrib.sitemaps`: static pages + all `/projects/<slug>/`), `/robots.txt` (disallowing `/dashboard/`, `/django-admin/`, `/admin/`), `Person` JSON-LD on home page (`name`, `jobTitle`, `alumniOf`, `sameAs`), default 1200×630 `static/images/og-default.png` with per-page `og:image`/`twitter:image` fallback, non-skipping heading hierarchy (`h1`→`h2` on `/projects/`), `aria-current="page"`, Escape + focus return on mobile menu & modals, zero `innerHTML` in `main.js`, verified §6A.4 zero hardcoded public copy, and enabled `CompressedManifestStaticFilesStorage` (`P2-10`). |
| `Phase 3 — Analytics Privacy & Accuracy (+ P2-4)` | 2026-12-29 | ✅ Done | Hardened `get_request_ip`/`get_client_ip` (`CF-Connecting-IP` → right-most valid proxy `X-Forwarded-For` → `REMOTE_ADDR`), replaced manual prefix checks with `ipaddress.ip_address().is_private`, stopped persisting raw IPs (stores daily-salted `sha256[:16]` hash), added bot User-Agent filtering and 30-min per-(visitor, page) deduplication, removed blocking `ip-api.com` lookup (`P2-4`), and replaced remaining "clicks"/"telemetry" wording with "page views"/"unique visitors". |
| `Phase 4 — Clean-up & Repo Hygiene` | 2026-12-29 | ✅ Done | Removed dead code/assets (`apps/blog/`, `static/style.css`, `static/images/grid.svg`, unused modal/drawer CSS), duplicate deploy files (`backend/deploy.sh`, `backend/passenger_wsgi.py`), stale Railway/GH-Pages configs (`Procfile`, `railway.json`, `runtime.txt`, `CNAME`), and outdated React/Vercel docs replaced with one accurate `README.md`; sanitized `backend/.env.example`; fixed `email_utils.py` (removed per-send `load_dotenv` & `DNS_NAME` mutation, switched error tracking to `threading.local()`); pruned stale `favicon_{id}_*.png` files in `round_favicon_view`; added custom `404.html` and standalone `500.html`. |
| `Phase 5 — CI Workflow & Final Smoke Tests` | 2026-12-29 | ✅ Done | Added `.github/workflows/test.yml` running `manage.py check`, `check --deploy --fail-level WARNING`, `makemigrations --check --dry-run`, `collectstatic --noinput`, and `manage.py test` on pushes and PRs to `main`; added empty-DB and fully seeded-DB smoke tests across `/`, `/projects/`, `/projects/<slug>/`, `/research/`, `/contact/`, `/robots.txt`, `/sitemap.xml`, and `/health/`. |
| `P2-3 — Non-Blocking Form Emails` | 2026-12-29 | ✅ Done | Added `dispatch_email_async` (`transaction.on_commit` + daemon thread with `close_old_connections()`) in `email_utils.py`, wired all 6 public form submission views (`page_views.py`) through it so slow SMTP never blocks visitor responses, while keeping `EMAIL_ASYNC_SEND=False` during tests for deterministic `mail.outbox` checks. |
| `R2-1 — Critical Fixes & Clean Wording` | 2026-12-29 | ✅ Done | Converted Tailwind color tokens to RGB triplets (`--*-rgb` + `resolve_accent_tokens`) so `bg-accent/80` (14-day chart bars) and `hover:bg-bg/60` compile cleanly; switched non-test cache to shared `FileBasedCache` for multi-worker cPanel Passenger sync; added `SERVE_MEDIA_VIA_DJANGO` production media fallback; removed unused `config/api_router.py`; eliminated remaining robotic/sci-fi wording in `dashboard_views.py` and `email_utils.py`. |
| `R2-2 — Editorial Typography & Visual Polish` | 2026-12-29 | ✅ Done | Self-hosted `Source Serif 4` variable WOFF2 (`50 KB`) paired with `Inter` & `JetBrains Mono` for `<h1>`/`<h2>` and publication titles; replaced arbitrary heading sizes with semantic `text-display`/`text-section`/`text-card-title` tokens; removed default repetitive section eyebrows; refined Hero & header CTA hierarchy (single primary button); omitted blank grey 16:9 placeholders on projects without images; added editable `SiteSetting.short_brand_text` (`site_settings/0010`) for crisp `360px` mobile headers. |
| `R2-3 — Academic & Scholarship Features` | 2026-12-29 | ✅ Done | Added dedicated printable `/cv/` page (`cv.html` + `@media print` CSS + `/cv/download/` PDF redirect + sitemap entry), editable `SiteSetting.research_interests` (`site_settings/0011`), `Education.thesis_title` & `advisor` (`education/0007`), deterministic `Research.bibtex` with one-click `Copy BibTeX` button, wired `Achievement` publicly to Home & `/cv/`, and added optional dated `NewsItem` strip (`core/0005`) with dashboard management. |
| `R2-4 — Security Headers & Dashboard UX` | 2026-12-29 | ✅ Done | Added `SecurityHeadersMiddleware` setting `Permissions-Policy` (`camera=(), microphone=(), geolocation=()`) and `Content-Security-Policy` (`default-src 'self'`, `object-src 'none'`, `frame-ancestors 'none'`); replaced inline `onclick` in `base.html` with `data-dismiss-parent`; added message search, unread-only filter, and Mark Read/Unread toggle in `/dashboard/messages/`. |
| `R3-1 — Live Production Bug Fixes (P9-1..P9-7)` | 2026-12-29 | ✅ Done | Added unified `global_social_links` in `site_content.py` (restoring GitHub/LinkedIn in Footer & `/cv/`); removed duplicate sentence on `/contact/`; made Highlights strip columns dynamic (`md:grid-cols-2`/`3`/`4`); added `Project.clean_summary` to fix mid-sentence cut-offs; made Experiments table auto-hide empty `Dataset` column and show `details` fallback; adapted Timeline heading to `"Education"` when Experience is empty; replaced redundant `About` nav default with `CV` and normalized ALL-CAPS `Hero.name` display. |
| `R3-2 — Classy Visual Craft Elevation (§11.1)` | 2026-12-29 | ✅ Done | Upgraded to warm editorial palette (`#FAFAF9` + `#FFFFFF` light / `#0B0D10` + `#12161C` dark, WCAG AA+ verified), frosted sticky header (`bg-bg/85 backdrop-blur-md`), refined Hero layout & `object-top` portrait frame, elevated project cards with subtle lift & image zoom, academic left-accent publications, balanced 2-column pill Skills grid, tabular-numeral Highlights with hairline dividers, and complete Footer navigation. |

---

## Pending Migrations to Run on Production (MySQL)

Back up production MySQL before deploying and running `manage.py migrate`:
1. `apps/contact/migrations/0010_alter_feedback_is_visible.py` — `AlterField` default only (no data modified).
2. `apps/research/migrations/0005_research_doi_research_publication_type_and_more.py` — 4 optional `AddField` columns (`doi`, `publication_type`, `venue`, `year`).
3. `apps/ai_lab/migrations/0003_alter_ailab_accuracy_alter_ailab_f1_score_and_more.py` — Metadata-only validator update.
4. `apps/education/migrations/0006_education_description.py` — Optional `TextField` (`description`).
5. `apps/site_settings/migrations/0007_remove_sitesetting_click_sound_and_more.py` — Removes unused sound columns.
6. `apps/hire/migrations/0003_hirerequest_currency.py` — Adds `currency` (`USD`/`BDT`, default `USD`).
7. `apps/site_settings/migrations/0008_remove_sitesetting_social_links_and_more.py` — Identity, validated PDF `cv_file`, social URLs, `og_image`, removes `social_links`.
8. `apps/projects/migrations/0006_project_is_live_project_outcome_project_role_and_more.py` + `0007_migrate_project_status_and_is_live.py` — Adds `role`, `year`, `outcome`, `is_live`, updates status labels, migrates legacy `research` status & `is_live`.
9. `apps/research/migrations/0006_research_authors_alter_research_contributors.py` + `0007_migrate_contributors_to_authors.py` — Adds ordered `authors` and copies legacy `contributors` into `authors`.
10. `apps/ai_lab/migrations/0004_alter_ailab_options_ailab_dataset_url.py` — Renames verbose name to `Experiment`, adds `dataset_url`.
11. `apps/experience/migrations/0004_alter_experience_options_experience_employment_type_and_more.py` — Adds `start_date`, `end_date`, `location`, `employment_type`.
12. `apps/contact/migrations/0011_contact_budget_contact_inquiry_type_contact_timeline.py` + `0012_migrate_legacy_inquiries_to_contact.py` — Adds `inquiry_type`, `budget`, `timeline` and copies legacy `HireRequest`/`ProjectAcquisition`/`ResearchContribution` into `Contact` (keeping legacy tables intact until Step 6).
13. `apps/site_settings/migrations/0009_sitesetting_accent_custom_hex_and_more.py` — Adds brand, theme, WCAG-validated accent colour, header CTA, footer, and email toggle fields.
14. `apps/core/migrations/0003_emailtemplate_highlight_homesection_inquirytype_and_more.py` + `0004_seed_site_content_defaults.py` — Creates §6A customization tables and idempotently seeds defaults without overwriting admin edits.
15. `apps/site_settings/migrations/0010_sitesetting_short_brand_text.py` — Adds optional compact `short_brand_text` for narrow mobile screens.
16. `apps/site_settings/migrations/0011_sitesetting_research_interests.py` — Adds optional `research_interests` text field.
17. `apps/education/migrations/0007_education_advisor_education_thesis_title.py` — Adds optional `thesis_title` and `advisor` academic fields.
18. `apps/core/migrations/0005_newsitem_alter_homesection_key_alter_pagecontent_key.py` — Adds optional `NewsItem` model and `cv`/`news`/`achievements` choices.
19. `apps/core/migrations/0006_alter_homesection_key_alter_pagecontent_key.py` — Adds `updates` page choice (`Updates & Honors`) and renames `about` section label to `Background & research focus`.
20. `apps/core/migrations/0007_hide_home_about_section.py` + `0008_restore_about_section_and_clean_nav.py` — Keeps the Home `about` section visible, removes the redundant `about` button from header navigation, and ensures `Updates` is ordered cleanly (`Projects · Research · Updates · CV · Contact`).

Also run `pip install -r backend/requirements.txt` on production to install `nh3`.

---

## Next Up

- **Completed:** Phase 0 (8/8), Phase 1 (22/22), Phase 2 (10/10), Phase 3, Phase 4, Phase 5, Redesign Steps 1–8, and Round 2 Steps `R2-1` through `R2-4` (all engineering, design, academic, security, and dashboard upgrades complete).
- **Remaining (owner-only after deploy):** **Step 9 / `R2-5` — Content Entry & Final Review (`REDESIGN_PLAN.md` §7)** — back up production MySQL, run `pip install -r backend/requirements.txt` and `./deploy.sh`, and enter/verify real profile, research, project, and CV content in `/dashboard/`.

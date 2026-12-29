# Redesign Plan — hijbullah.me

> **For the implementing agent.** This is the design and content spec. Build it in the order given in §9.
> **Prerequisite:** Phase 0 and Phase 1 of `FIX_AND_UPDATE_PLAN.md` are merged.
> **Goal in one line:** a **fast, accurate, standard** portfolio for a software developer and applied-AI researcher. It should read like a well-made engineering résumé, not a landing page: professional, quiet and modern, with no gimmicks.

---

## 1. Who the site is for, and what it must say

**Owner (from public profiles, checked 2026-12-27):** Md. Taher Bin Omar Hijbullah. Dhaka, Bangladesh. BSc in CSE from IUBAT (2026). Python/Django developer with applied AI/ML and computer vision research. GitHub: `hijbullahx`.

**Visitors, in priority order:**
1. Recruiters and hiring engineers, who need the role, stack, proof of shipped work, CV and contact within 30 seconds.
2. Professors and research collaborators, who need publications with venue, DOI and author list, plus the research interests.
3. Freelance clients, who need live projects, what was built, and an easy way to make contact.

**The current problem is an inconsistent identity.** The site and its emails use five different titles:
- "Python / Django Developer • AI/ML Enthusiast • Research Enthusiast"
- "AI & Robotics Researcher" (in the contact email signature)
- "AI Engineer" (README and admin)
- "Developer & Researcher" (page title)
- "Software Developer / AI & Computer Vision Researcher" (GitHub README)

**Use exactly one, everywhere.** That means the site, the `<title>`, the meta and OG tags, the email signatures and the CV. Recommended:

> **Software Developer · Python & Django**
> Applied AI & Computer Vision research

The second line is the subtitle. Avoid "Enthusiast", which sounds junior, and "AI Engineer", which overclaims next to the current evidence. The final wording is the owner's call, but it must be the same in every place. Store it in `SiteSetting.job_title` and `SiteSetting.subtitle`.

**One-sentence summary (draft, owner to approve):**
> I build production web systems with Python and Django — several running live at IUBAT — and do applied computer-vision research (YOLO, attention models) published at IEEE PECCII 2026.

---

## 2. Design direction

**Tone:** an engineering document with good typography. Think of a well-made academic homepage combined with a clean product résumé.

| Keep | Remove |
|------|--------|
| Dark and light themes (default = **system preference**) | Typing animation in the hero |
| Teal as the single accent colour (it is already the brand) | Pulsing "live" dots, glow and blur halos, `backdrop-blur` cards |
| Card grid for projects | Floating "channels dock" at the bottom (it covers content on mobile) |
| Project filters | Mono font used for body labels everywhere |
| | "Executive / telemetry / transmission / clearance" wording |
| | "Acquire this project" flow (it reads as odd for student/university projects) |
| | Separate Hire drawer, Research-contribution, AI-collaboration and Acquisition forms (merged into **one** contact form) |
| | Emoji icons in headings (💼 🎓 📍) |

**The design is fixed in code, but the content is not.** Layout, spacing and components are built by the developer. **Every piece of text, every image, every section heading, section visibility and order, the accent colour, SEO tags and email wording are edited from `/dashboard/`.** The site ships with sensible defaults, so it looks complete on a fresh database. The admin can change any of them without touching code. Section §6A has the full spec and overrides anything in this document that sounds hardcoded.

**Rules:**
- Motion: hover colour and border transitions of 150 ms only. Respect `prefers-reduced-motion`.
- No gradients except one neutral placeholder for missing images.
- Shadows: none in dark mode, `shadow-sm` at most in light mode.
- Content max-width is **1120px**. Reading text max-width is **68ch**.
- Every number on the site comes from the database, with no "+" and no rounding up.

---

## 3. Design system (tokens)

Replace the Tailwind CDN with a **compiled** stylesheet (see `FIX_AND_UPDATE_PLAN.md` P2-1).

**Build (no Node needed):**
1. Download the Tailwind **v3.4 standalone CLI** for Windows into `tools/` and add `tools/` to `.gitignore`.
2. Create `backend/tailwind.config.js` with `content: ["./templates/**/*.html", "./static/js/**/*.js", "./apps/**/*.py"]` and `darkMode: "class"`.
3. Input `backend/static/src/site.css` (`@tailwind base; @tailwind components; @tailwind utilities;` plus the components below). Output `backend/static/css/site.css`, built with `--minify`. **Commit the output**, because the cPanel server does not build it.
4. Add a `make css` (or `build_css.bat`) script, and document it in the README.
5. Delete `static/css/main.css` and all the `html.light ... !important` overrides. Use only Tailwind `dark:` variants.

**Colour tokens** (CSS variables in `site.css`, mapped in `tailwind.config.js`):

| Token | Light | Dark | Use |
|-------|-------|------|-----|
| `--bg` | `#FFFFFF` | `#0C0E10` | page |
| `--surface` | `#F8FAFC` | `#14171A` | cards, sections |
| `--border` | `#E2E8F0` | `#23272B` | 1px borders |
| `--text` | `#0F172A` | `#E6E8EA` | body |
| `--muted` | `#475569` | `#9AA3AD` | secondary text |
| `--accent` | `#0F766E` (teal-700) | `#2DD4BF` (teal-400) | links, primary button, focus ring |
| `--accent-fg` | `#FFFFFF` | `#04201D` | text on the accent colour |

All text must meet **WCAG AA** contrast. Check `--muted` on `--surface` in both themes.

**Typography:** **Inter** (variable, self-hosted WOFF2 in `static/fonts/`) for everything, and **JetBrains Mono** only for code, DOIs and small metadata. Delete Plus Jakarta Sans.

| Role | Size / weight |
|------|---------------|
| H1 (name) | 40px desktop, 32px mobile, 700, tracking-tight |
| H2 (section) | 24px, 650 |
| H3 (card title) | 17px, 600 |
| Body | 16px, line-height 1.65 |
| Small / meta | 13–14px, `--muted` |

**Spacing:** sections use `py-16` on mobile and `py-20` on desktop. Cards use `p-5`/`p-6`, `rounded-xl`, a 1px `--border`, and no blur.

**Components** (build them as Django `{% include %}` partials in `templates/components/`):
`button.html` (primary/secondary/ghost), `card_project.html`, `publication_item.html`, `section_header.html`, `tag.html`, `timeline_item.html`, `form_field.html` (label, input and error), `empty_state.html`, `icon.html` (inline SVG sprite: github, linkedin, mail, scholar, orcid, external, download, phone).

---

## 4. Information architecture

```
/                     Home
/projects/            All projects (filter by type/stack)
/projects/<slug>/     Project case study (NEW, uses existing Project.slug)
/research/            Publications + ongoing research + experiments (AI/ML Lab merged here)
/contact/             One contact form + direct channels
/cv/                  Redirects to the CV PDF (NEW, SiteSetting.cv_file)
/ai-ml/               301 → /research/#experiments
/sitemap.xml, /robots.txt   (NEW)
```

**Header nav:** `Projects · Research · About · Contact`, plus a theme toggle, plus a **"Download CV"** button. "About" links to `/#about`.
**Footer:** name and title, the GitHub, LinkedIn, Email and Google Scholar/ORCID links (if they exist), © year, a one-line privacy note about analytics.

---

## 5. Page specs

### 5.1 Home `/`

The order below is the **default** order. The admin can reorder sections, hide them, and edit each section's eyebrow, heading, intro and button labels (§6A). **A list section with no items is hidden automatically.** Remove the `|default:"..."` filler that is hardcoded in `home.html`: defaults now live in one place, `apps/core/defaults.py`, are seeded into the database, and can be edited from the dashboard.

1. **Hero** (two columns on desktop, stacked on mobile)
   - Left: the name as H1, the title (§1), the subtitle, and a 2-sentence summary.
   - Primary buttons: **View projects** and **Download CV**. Secondary: **Contact**.
   - A row of small icon links: GitHub, LinkedIn, Email, Scholar.
   - An optional availability line in plain text, e.g. "Open to software engineering roles and research collaboration — Dhaka / Remote." Store it in `SiteSetting.availability`. No pulsing dot.
   - Right: the photo, 280–320px, `rounded-2xl`, 1px border, with explicit `width`/`height`.
2. **Highlights strip** (3–4 facts, all computed from the DB, no "+"). For example:
   - "1 peer-reviewed IEEE publication", computed from `Research` with `publication_type=conference|journal` and `status=published`
   - "5 systems running live", computed from `Project` with `live_link` and `is_live=True`
   - "BSc CSE, IUBAT · 2026"
3. **About** (`id="about"`): 1–2 short paragraphs (`About.long_bio`) and 3 bullet "Currently" items (`About.mission_statement` split by line).
4. **Selected projects:** the 3 cards where `featured=True`, then "All projects →".
5. **Research:** up to 3 items in publication format (§5.3), then "All research →".
6. **Skills:** grouped **text lists**, not chips with counts. For example: Languages: Python, JavaScript, SQL, C/C++ · Backend: Django, DRF, PostgreSQL, MySQL · AI/CV: PyTorch, YOLO, OpenCV · Tools: Git, Docker · IoT: ESP32/ESP8266. Remove the `level` field from the UI, because percentage bars add no information.
7. **Experience & Education:** a single timeline with the newest entry first. Each item shows the role/degree, organisation, dates, location and one or two lines of description.
8. **Testimonials:** only if at least one **approved** item exists. Remove the "Write feedback" button from the homepage. A review link can be sent privately to clients instead, e.g. `/feedback/?t=<token>` (optional).
9. **Contact CTA:** one sentence and a "Get in touch" button.

### 5.2 Projects `/projects/` and `/projects/<slug>/`

**List:** a heading with the exact count, filter chips (All · Featured · by tag), and a search box. Cards are the same size (no `col-span-2` for featured cards). Each card shows the cover image (16:9, WebP, lazy), status ("Live", "In development", "Completed"), year, title, a one-line summary, up to 4 tags, and links (Live ↗, Code ↗, Case study →).

**Detail page (new):** `projects/<slug>/` with these blocks. Hide any that are empty.
- Title, one-line summary, status, year, **my role** (new field), and the stack as tags.
- Buttons: Live site ↗, Source code ↗.
- **Problem**, then **What I built** (`full_description`), then **Architecture** (`architecture_overview`, rendered as a list or code block), then **Outcome / impact** (new field `outcome`, e.g. "Used daily by the IUBAT library").
- A screenshot gallery from `ProjectImage`, with captions.
- "Next project →".
- Per-page `<title>`, meta description, OG image (the cover), and JSON-LD `CreativeWork`/`SoftwareSourceCode`.

Remove the project modals and the acquisition modal.

### 5.3 Research `/research/`

**Publications** (an academic list, newest first), each item in citation style:

```
QuickTap: A Cost-Effective IoT-Based Anti-Proxy Attendance System with Real-Time Web Monitoring
H. Rahman, S. A. H. Pranto, M. A. Hossain, A. S. Hussein, **M. T. B. O. Hijbullah**
IEEE PECCII 2026 · Conference paper · Published
[DOI 10.1109/PECCII70991.2026.11662010]  [PDF]  [Abstract ▾]
```

- The owner's name is **bold** inside the author list. The authors are listed in their true order. Accuracy matters here.
- The badge text comes from the data (`venue`, `year`, `publication_type`, `status`). **Never hardcode "IEEE".**
- The abstract is collapsible with a native `<details>`, so no JS is needed.

**Presented / under review / ongoing:** the same format, with an honest status. For example: "Attention-Guided YOLOv11 for Object Detection in Unstructured Bangladeshi Traffic — ICEFronT 2026 · Presented". This paper is listed on GitHub but **missing on the site**; add it.

**Experiments (`id="experiments"`)**, replacing the AI/ML Lab page: a compact table with columns Model · Dataset · Metric(s) · Link. Show metrics only when they are set, formatted `93.3%` from values stored as 0–100.

Remove the "Contribute to this research" and "Collaborate" modals. The contact form has an inquiry type "Research collaboration" instead.

### 5.4 Contact `/contact/`

- Left: a short line ("Best way to reach me is email; I reply within 2 working days"), the email with a copy button, LinkedIn, GitHub, and WhatsApp/phone **only if the owner wants it public**.
- Right: **one form** with these fields:
  - Name
  - Email
  - **Inquiry type**: General · Job opportunity · Freelance project · Research collaboration
  - Subject
  - Message
  - Budget and timeline: optional, shown only for "Freelance project", with plain text inputs and no currency assumption
  - A hidden honeypot field
- After submitting, show an inline success state on the same page, not a toast on another page.
- Backend: add `inquiry_type`, `budget`, `timeline` fields to `Contact`. Retire `HireRequest`, `ProjectAcquisition` and `ResearchContribution` from the public site. Keep their tables until existing data is migrated with a data migration that copies them into `Contact`, then remove them.

### 5.5 Admin dashboard `/dashboard/`

Same visual tokens, but a **separate layout** (`templates/dashboard/base_dashboard.html`) that does not extend the public `base.html`. It has a left sidebar and **one URL per section** instead of one 3,785-line page:

```
/dashboard/                 Overview (page views 30d, unique visitors, new messages, quick links)
/dashboard/inbox/           Site messages (Contact) + Mailbox (IMAP) tabs
/dashboard/profile/         Hero + About + SiteSetting (title, subtitle, availability, CV upload, social links)
/dashboard/projects/        list → add/edit form (incl. tags, role, outcome, images)
/dashboard/research/        list → add/edit (venue, year, DOI, type, authors, PDF)
/dashboard/experiments/     list → add/edit
/dashboard/experience/      list → add/edit (Experience + Education)
/dashboard/skills/          list → add/edit
/dashboard/achievements/    list → add/edit  (NEW – currently missing)
/dashboard/testimonials/    approve / hide / reply / reorder
/dashboard/channels/        contact links
/dashboard/pages/           (NEW) per-page text + SEO, home sections: heading, intro, button labels, show/hide, drag order
/dashboard/appearance/      (NEW) accent colour, default theme, logo/brand text, favicon, OG image, nav + footer labels
/dashboard/emails/          (NEW) auto-reply subject/body per inquiry type, signature, admin-alert on/off
```

Every page above has a **"Reset to default"** button on each field group, and a **"View on site ↗"** link.

- Every form is a Django `ModelForm`, rendered with the `form_field.html` partial so field errors show inline.
- The tables have consistent columns, and their only actions are **Edit** and **Delete** (with a confirm dialog).
- Drag reorder stays for ordered lists (Sortable is self-hosted).
- Plain wording: "Messages", "Page views", "Send email", never "telemetry" or "transmission".

---

## 6. Content model changes (migrations)

| Model | Add | Remove / change |
|-------|-----|-----------------|
| `SiteSetting` | `job_title`, `subtitle`, `summary`, `availability`, `location`, `cv_file` (PDF, validated), `github_url`, `linkedin_url`, `scholar_url`, `orcid_url`, `og_image` | remove `click_sound*`, `empty_click_sound*`, `sounds_enabled`, `social_links` (JSON, unused) |
| `Project` | `role`, `year`, `outcome`, `is_live` (bool) | `status` labels: Live / In development / Completed / Archived |
| `Research` | `venue`, `year`, `doi`, `publication_type` (journal/conference/preprint/thesis/presented/in-progress), `authors` (ordered text, one per line) | keep `contributors` only until the data is migrated into `authors` |
| `AILab` → rename the verbose name to "Experiment" | `dataset_url` | validate metric ranges to 0–100 |
| `Experience` | `start_date`, `end_date`, `location`, `employment_type` | order by `start_date` desc; keep `duration` only as a display override |
| `Education` | `description` (the template already expects it) | |
| `Contact` | `inquiry_type`, `budget`, `timeline` | |
| `Feedback` | default `is_visible=False` | |

---

## 6A. Everything is editable from the dashboard, with defaults (mandatory)

**Rule for the agent:** no visitor-facing text and no image may be hardcoded in a template. The only exceptions are accessibility-only strings (`aria-label` fallbacks), form-validation messages and legal boilerplate. **If a visitor can read it, the admin can change it.**

### 6A.1 How defaults work

1. **One source of defaults:** `backend/apps/core/defaults.py` holds a dict for every editable key, with the default text in English. Seed each one with a neutral, factual default (for example: section heading "Selected projects", button label "View projects", contact intro "I usually reply within two working days."). These replace the scattered `|default:"..."` strings in today's templates.
2. **Seeded into the DB:** a data migration, plus an idempotent `manage.py seed_site_content` command, creates every row from `defaults.py` using `get_or_create`. **It never overwrites what the admin has already edited.** So on a fresh install the site is complete, and the dashboard shows the defaults filled in, ready to edit.
3. **Runtime fallback:** a template tag such as `{% site_text "home.projects.heading" %}` reads the DB value. If the value is blank or missing, it falls back to `defaults.py`. So the site never shows an empty heading, even if a row is deleted.
4. **Reset:** every field group in the dashboard has "Reset to default", which copies the value back from `defaults.py`.
5. **Caching:** all editable content is cached (one query per request at most) and the cache is cleared on save with `post_save`/`post_delete` signals. Saves must appear on the site immediately.

### 6A.2 What the admin can customize

| Area | Editable from the dashboard | Model |
|------|-----------------------------|-------|
| **Identity** | name, job title, subtitle, short summary, long bio, availability line, location, profile photo, About image, CV PDF | `SiteSetting`, `Hero`, `About` |
| **Brand and appearance** | header brand text (default: your name), logo image (optional, otherwise the text is shown), favicon (otherwise one is generated from the profile photo), default theme (system/light/dark), **accent colour** | `SiteSetting` |
| **Navigation and footer** | nav item labels, show/hide per item, order, header CTA label (default "Download CV") and target, footer text, footer links, privacy note | `NavItem` (label, url_name or url, order, is_visible), `SiteSetting.footer_text` |
| **Pages** (home, projects, research, contact) | page `<title>`, meta description, OG image, page heading, intro paragraph | `PageContent` (key, title, meta_description, og_image, heading, intro) |
| **Home sections** | per section: eyebrow, heading, intro, button label and link, **show/hide**, **order** (drag), item limit (e.g. how many featured projects) | `HomeSection` (key from a fixed list: hero, highlights, about, projects, research, skills, timeline, testimonials, contact_cta; `eyebrow`, `heading`, `intro`, `cta_label`, `cta_url`, `is_visible`, `display_order`, `item_limit`) |
| **Highlights strip** | each fact's label, and its value **either** computed automatically (choices: published papers, live projects, total projects, years of experience) **or** typed by hand | `Highlight` (label, source = auto metric \| manual, manual_value, order, is_visible) |
| **Lists** | projects, research, experiments, experience, education, skills, achievements, testimonials, channels: every text field and every image | existing models (§6) |
| **Contact page** | intro text, reply-time note, inquiry-type options with their labels and order, success message, which channels appear | `PageContent`, `InquiryType` (label, order, is_active, show_budget_fields) |
| **Emails** | auto-reply subject and body per inquiry type, the email signature (title, links), and toggles for "send auto-reply" and "notify me" | `EmailTemplate` (key, subject, body_text, is_enabled). Bodies are **plain text with placeholders** such as `{name}` and `{site_url}`, rendered with `str.format_map` over a fixed safe set of keys and HTML-escaped into the branded wrapper. Visitor-typed text is never echoed (see FIX P0-3). |
| **Messages on the site** | form success and error banners, empty-state text ("No projects yet") | `site_text` keys in `defaults.py` |

### 6A.3 Guardrails, so customization can't break the design

- **Accent colour:** offer **presets** (Teal (default), Blue, Indigo, Emerald, Slate) that already pass WCAG AA in both themes, plus an optional custom hex. When a custom hex is used, the server checks contrast against both backgrounds and rejects it with a clear message if it fails. The colour is applied as a CSS variable (`--accent`) in `base.html`, so the CSS doesn't need rebuilding.
- **Images:** every image field uses the validators in `apps/core/validators.py`. Images are resized on upload to WebP (FIX P1-12). The dashboard shows the recommended size next to each field (photo 800×800, cover 1600×900, OG 1200×630) and a live thumbnail preview.
- **Text length:** each field gets a `max_length` and a character counter in the form (for example, meta description ≤ 155 and hero summary ≤ 280), so long text can't break the layout.
- **Rich text:** none. Long fields are plain text, where blank lines become paragraphs (`linebreaks` filter) and URLs become links (`urlize`). This keeps the site safe (no HTML injection) and consistent.
- **Order and visibility:** drag-and-drop reordering and on/off switches. The hero and contact pages cannot be hidden, because the site needs them.
- **Preview:** "View on site ↗" opens the page. Optionally, add a "Preview" toggle that shows hidden sections to logged-in staff only.

### 6A.4 Done when

- `grep` over `templates/` (excluding `dashboard/` and `components/`) finds **no English sentences** outside `{% site_text %}` or model fields. Add a test that loads each public page against a freshly seeded DB and checks that every `HomeSection`/`PageContent` heading appears in the HTML.
- Editing any heading, image, nav label, accent colour or email text in the dashboard changes the live site **without a deploy**, and "Reset to default" restores it.
- A fresh database plus `migrate` plus `seed_site_content` gives a complete, presentable site.

---

## 7. Content to enter (accuracy checklist for the owner)

The agent must **not invent content**. Use only facts the owner confirms. Known facts and gaps found on 2026-12-27:

- [ ] Choose the one title from §1 and update the GitHub README to match.
- [ ] **Email:** the site uses info@hijbullah.me and the GitHub README uses a Gmail address. Pick one public address.
- [ ] **Research:** add the ICEFronT 2026 paper (status "Presented"). Enter the QuickTap authors in their real order, with the DOI.
- [ ] **Projects:** fix the PyLibrary source link (`0xh7ml/PyLibrary` vs `hijbullahx/library-lab-portal`) and the IntelliGrade live link (`intelligrade.dsr.iubat.ac.bd` vs `dsr.iubat.ac.bd`). For each project, add **your role**, the **year** and a one-line **outcome**.
- [ ] **Experience:** the section is empty. Add only real roles, such as internships, research-group positions or paid client work like Helpline Hello Naogaon, if you were in that role. If there are none, hide the section, which is better than inventing.
- [ ] **Skills:** enter the full list from the GitHub README; there are only 4 items today.
- [ ] Upload a current **CV PDF**.
- [ ] Choose whether the phone/WhatsApp number stays public.
- [ ] Achievements and certifications, if any are real. Otherwise the section stays hidden.
- [ ] "HijbullahHub" vs your name: use **your name** as the site brand in the header and the email header. Keep "HijbullahHub" only as the repo name.

---

## 8. SEO, sharing and accessibility (standard checklist)

- `<title>`: `{Page} — Md. Taher Bin Omar Hijbullah`. Each page has a meta description (≤155 chars) and a canonical URL.
- Open Graph and Twitter tags, plus a default `og_image` (1200×630, a simple name and title card).
- JSON-LD: `Person` on the home page (name, jobTitle, alumniOf IUBAT, sameAs [GitHub, LinkedIn, Scholar]), and `ScholarlyArticle` for each publication.
- `django.contrib.sitemaps` → `/sitemap.xml` (home, projects, each project, research, contact). `/robots.txt` disallows `/dashboard/` and `/django-admin/`.
- Accessibility:
  - A skip-to-content link and one `<h1>` per page.
  - Every input has a `<label for>`. Every icon-only link has an `aria-label`.
  - A visible focus ring using `--accent`. Modals and menus are keyboard-operable, with focus returning to the trigger.
  - Images have meaningful `alt` text; decorative ones use `alt=""`.
- Performance budget per public page: total JS < 15 KB (only theme, menu, filter and copy), CSS < 30 KB gzip, no third-party scripts, LCP image preloaded on the home page.

---

## 9. Build order (one PR each)

1. **Foundation:** Tailwind standalone build, tokens, self-hosted fonts, new `base.html` (header, footer, skip link, SEO blocks), `components/` partials. Delete `main.css`. *Done when:* the old pages still render with the new base and there is no CDN script.
2. **Models and migrations** from §6, including the data migrations (contributors → authors, hire/acquisition/contribution → Contact). *Done when:* `makemigrations --check` is clean and existing data is preserved.
2b. **Customization layer** from §6A: `defaults.py`, the `PageContent`/`HomeSection`/`NavItem`/`Highlight`/`InquiryType`/`EmailTemplate` models, the `{% site_text %}` tag, the seed command, caching and signals. Build this **before** any page, so every page is written against it from the start. *Done when:* the §6A.4 checks pass on a fresh database.
3. **Home page** per §5.1. *Done when:* every section hides when it is empty and every number is computed.
4. **Projects list and detail pages** per §5.2. *Done when:* `/projects/<slug>/` works and the modals are gone.
5. **Research page** with experiments merged in, and the `/ai-ml/` 301. *Done when:* the badges come from data and the DOI links work.
6. **Contact page** with the single form. *Done when:* each inquiry type is saved and emailed correctly with escaped HTML.
7. **Dashboard split** into per-section pages with ModelForms (§5.5), including the new Pages, Appearance and Emails screens. *Done when:* every model in §6 and §6A can be created, edited and deleted from `/dashboard/`, including achievements, research and experiments, and every field group has "Reset to default".
8. **SEO and a11y pass** (§8): sitemap, robots, JSON-LD, OG image. *Done when:* Lighthouse mobile scores ≥ 95 in all four categories on `/`, `/projects/` and `/research/`.
9. **Content entry with the owner** (§7), then the final review in both themes at 360px, 768px and 1280px widths.

**Definition of done for the redesign:**
- No CDN scripts and no inline `innerHTML` of untrusted data.
- No visitor-facing text or image is hardcoded. Everything is editable from `/dashboard/` and has a default (§6A).
- All tests pass, Lighthouse scores ≥ 95, and the title is identical everywhere.
- Every claim on the site can be traced to a database row the owner entered.

---

## 10. Round 2 Redesign Upgrade (v2 — Classy, Human-Crafted & Scholarship-Ready)

Steps 1–8 above built a clean, fast, accessible foundation (`5.47 KB` gzipped CSS, `10.4 KB` JS, zero CDN, full §6A customization). A second-pass design and academic-credibility review (for MSc/PhD scholarship committees, potential supervisors, and senior engineering hiring managers) identified specific refinements that elevate the site from "clean template" to **unmistakably human-crafted, modern, classy, and academically authoritative** — with zero cinematic effects or AI clichés.

### 10.1 Eliminating Remaining "AI-Built" Tells

1. **Stop putting uppercase monospace eyebrows on every section:** Currently `section_header.html` renders a tiny uppercase mono eyebrow (`WORK`, `RESEARCH`, `SKILLS`, `BACKGROUND`, `CONTACT`) above every `<h2>`. That pattern is one of the strongest tells of AI-generated portfolios.
   - *Fix:* Make eyebrows optional and off by default in `defaults.py`. Let clean headings, generous whitespace, and crisp `1px` dividers carry the hierarchy naturally.
2. **Fix Hero CTA duplication & visual weight:** Currently `home.html` renders **two** solid accent primary buttons side-by-side (`View projects` + `Download CV`), plus `Contact`, AND another solid `Download CV` button in the sticky navbar right above it.
   - *Fix:* One primary CTA in the Hero (`View projects` or `Curriculum Vitae`), one quiet secondary button (`Contact`), and a clean understated `CV` nav link (or subtle outline button) in the header — never two competing solid accent buttons side by side.
3. **Remove empty grey 16:9 placeholder rectangles on project cards:** Currently `_card_project_inner.html` renders a blank `.img-placeholder` 16:9 box when a project has no screenshot, which reads as an unfinished template.
   - *Fix:* Only render the media container when the project actually has a `featured_image` or gallery image. Cards without screenshots render as clean, typographic editorial cards with tighter visual density.
4. **Mobile header name balance (`360px`):** `"Md. Taher Bin Omar Hijbullah"` truncates awkwardly next to the theme toggle and menu button on narrow phones.
   - *Fix:* Add an editable `short_brand_text` field on `SiteSetting` (default `"Taher Hijbullah"`) shown on `< 640px`, with the full name on `sm:` and above.
5. **Semantic typography scale & refined editorial pairing:**
   - Replace scattered arbitrary sizes (`text-[32px]`, `text-[40px]`, `text-[17px]`) with named tokens in `tailwind.config.js`.
   - **Classy editorial direction (recommended):** Pair self-hosted **Source Serif 4** (variable Latin WOFF2, ~42 KB, `font-display: swap`) for display headings (`<h1>`, `<h2>`, and publication titles) with **Inter** for body/UI and **JetBrains Mono** strictly for years, DOIs, and numeric metrics. This serif-heading + clean-sans-body pairing immediately reads like a refined academic / editorial personal website (like top university researchers and senior engineers) rather than a generic SaaS template. *(Alternative if you prefer all-sans: tighter-tracked Inter with refined hairline rules and warm stone neutrals `#FAFAF9` / `#111315`.)*

### 10.2 Academic & Scholarship Credibility Features (High Impact for Admissions & Supervisors)

Professors and scholarship reviewers decide whether to read further in the first **15 seconds**. Add these focused, high-signal, auto-hiding academic features (all editable from `/dashboard/`):

1. **Dedicated Printable `/cv/` Page (HTML + PDF Download):**
   - Instead of `/cv/` only redirecting to a PDF (or bouncing to `/contact/` if no PDF is uploaded yet), serve a clean, structured **Curriculum Vitae** page at `/cv/` with:
     - Top action bar: **"Download PDF"** (when `SiteSetting.cv_file` is uploaded) + **"Print / Save PDF"** button (`window.print()`) with a clean `@media print` stylesheet (hides header/footer/buttons, crisp monochrome print typography).
     - Structured academic sections pulled live from the DB: **Education** (with CGPA, thesis title, advisor), **Research Interests**, **Publications**, **Experience**, **Selected Projects**, **Honors & Awards (`Achievement`)**, and **Technical Skills**.
   - Keep `/cv/download/` serving the raw PDF redirect so direct PDF links continue to work.
2. **Research Interests Statement:**
   - Add an editable `research_interests` field (one topic per line, e.g., *Computer Vision & Object Detection*, *Edge AI & Embedded IoT Systems*, *Applied Machine Learning for Developing Regions*) on `SiteSetting` / Profile, rendered as a clean scannable list on the Home page (under About), `/research/`, and `/cv/`.
3. **One-Click `Copy BibTeX` on Every Publication:**
   - In `publication_item.html`, add a quiet `BibTeX` button next to `DOI` and `PDF` that copies a clean, properly formatted `@inproceedings` / `@article` / `@misc` BibTeX citation generated deterministically from the publication's `authors`, `title`, `venue`, `year`, and `doi`.
4. **Honors, Awards & Scholarships Section (`Achievement`):**
   - Wire the existing `Achievement` model (currently only in the dashboard!) into `home_view` and `/cv/` as a clean, chronological list (date · title · issuer · optional verification link), auto-hiding when empty.
5. **Education Academic Metadata:**
   - Add optional `thesis_title` and `advisor` fields to `Education` (plus `honors` or using `description`) so scholarship committees can immediately see B.Sc. thesis topic, supervisor, and CGPA in the timeline and `/cv/`.
6. **Optional Dated News / Updates Strip (`NewsItem` model, auto-hiding):**
   - Short dated one-liners (e.g., *Feb 2026 — Paper "QuickTap" published at IEEE PECCII 2026*; *Jan 2026 — Presented traffic detection paper at ICEFronT 2026*), max 4–5 items shown on Home with an optional link. Auto-hides if empty. This is one of the strongest authenticity signals on real academic sites.
7. **Full §6A Coverage for Component UI Labels:**
   - Move remaining hardcoded micro-labels in components (`Live`, `Code`, `Case study`, `Abstract`, `Copy`, `BibTeX`, `Model`, `Dataset`, `Metric(s)`, `Link`, `View`) into `defaults.py` (`SiteText`) so literally every visitor-readable string is dashboard-editable.

### 10.3 Round 2 Build Order (Step-by-Step with Owner Approval)

1. **R2-1 — Critical Fixes & Clean Language (`P6-1`–`P6-4`, `P7-1`):** Fix RGB color tokens so opacity classes (`bg-accent/80`, `hover:bg-bg/60`) work, switch to `FileBasedCache` for multi-worker Passenger sync, add safe production `/media/` fallback docs/setting, replace all remaining robotic/sci-fi wording in dashboard & emails, and remove unused `api_router.py`.
2. **R2-2 — Visual Refinement & Editorial Typography (§10.1):** Self-host **Source Serif 4** (optional toggle or default editorial pairing), remove repetitive section eyebrows, fix Hero CTA hierarchy (1 primary + 1 secondary + subtle header CV), remove blank grey project placeholders, add `short_brand_text` for crisp 360px mobile header, and clean semantic type scale.
3. **R2-3 — Academic & Scholarship Features (§10.2):** Add printable `/cv/` page + `@media print` CSS, wire `Achievement` to Home & `/cv/`, add `research_interests`, `Education.thesis_title`/`advisor`, `Copy BibTeX` on publications, and optional `NewsItem` strip — all editable from `/dashboard/` with "Reset to default".
4. **R2-4 — Security Headers, Dead-Route Cleanup & Dashboard UX (`P7-2`–`P7-4`):** Add `Permissions-Policy` & `Content-Security-Policy` headers, remove inline `onclick` in `base.html`, retire obsolete legacy POST endpoints, add message search/mark-read in `/dashboard/messages/`, and drag-reorder for Research & Experiments.
5. **R2-5 — Final Content Entry (§7) & Cross-Viewport Review:** Populate real production content in `/dashboard/` and verify light/dark + print layout at `360px`, `768px`, and `1280px`.

---

## 11. Round 3 — Visual Craft Elevation & Live-Site Polish

Reviewing the live deployed site (`https://hijbullah.me/`) showed that while it is fast and clean, it currently reads slightly **too flat / wireframe-like** — uniform white bands with identical borders, missing footer social links, a 3-of-4 highlights gap, sparse 4-row skills list, and raw truncated DB descriptions. Round 3 aims for **quiet, modern, high-craft professionalism** (classy, warm, updated, zero cinematic effects, zero AI gimmicks).

### 11.1 Elevated Visual Design System (Warm, Refined, High-Craft)

1. **Warmer, richer neutral palette (zero clinical/wireframe feel):**
   - **Light mode:** Warm editorial off-white canvas (`--bg: #FAFAF9`), crisp pure-white elevated cards (`--surface: #FFFFFF`), refined stone borders (`--border: #E7E5E4`), deep ink (`--text: #111827`), warm slate muted (`--muted: #52525B`), signature deep teal (`--accent: #0F766E`).
   - **Dark mode:** Deep obsidian-slate canvas (`--bg: #0B0D10`), elevated graphite cards (`--surface: #12161C`), crisp hairline borders (`--border: #222831`), soft off-white ink (`--text: #F1F5F9`), muted steel (`--muted: #94A3B8`), refined teal (`--accent: #2DD4BF`).
2. **Subtle frosted sticky header (`bg-bg/85 backdrop-blur-md`):**
   - Clean, purposeful navigation: **`Projects · Research · CV · Contact`** (no redundant `About` anchor; right-side button is `"Download PDF"` pointing to `/cv/download/` only when a CV PDF is uploaded).
3. **Hero with poise & balance:**
   - Quiet availability/location hairline row at the top (no pulsing dot), Title Case `Source Serif 4` display name (never ALL CAPS), unified role title + research focus, refined portrait (`rounded-2xl`, `ring-1 ring-border shadow-md`, `object-cover object-top`), single primary CTA (`View projects`) + secondary (`Curriculum Vitae` / `Contact`), and consistent social links.
4. **High-craft cards & sections:**
   - **Highlights strip:** Dynamic columns matching item count (`md:grid-cols-2` / `3` / `4`) with subtle `md:divide-x` hairline dividers and `tabular-nums`.
   - **Project cards:** Subtle hover elevation (`hover:-translate-y-0.5 hover:shadow-md`), gentle image scale on hover (`group-hover:scale-[1.02]`), clean status badge, complete-sentence `clean_summary`, tech tags, and crisp action row (`Live ↗` · `GitHub` · `Read more →`).
   - **Publication items:** Classic academic styling with quiet `border-l-2 border-accent pl-5`, serif title, bold owner name, venue/year pill, and action bar (`DOI` · `Paper` · `PDF` · `BibTeX` · `Abstract`).
   - **Skills section:** Balanced **2-column card grid** of categories with clean neutral pills (looks substantial whether 4 skills or 30 skills exist).
   - **Timeline:** Smart heading (`Education` when no experience exists yet) with prominent CGPA, thesis title, and advisor.
   - **Experiments table:** Auto-hide empty `Dataset` column and show 1-line `details` fallback when numeric metrics are absent.
   - **Footer:** Unified `global_social_links` (GitHub, LinkedIn, Scholar, ORCID, Email), clean site nav links, copyright, and privacy note.

### 11.2 Live Production Data Checklist (Owner Action in `/dashboard/` After Deploying R3)

1. `/dashboard/profile/`: Fix `Hero.name` from ALL CAPS `"MD TAHER BIN OMAR HIJBULLAH"` to `"Md. Taher Bin Omar Hijbullah"`, add `research_interests`, Scholar/ORCID URLs, upload CV PDF, and make `About → Currently` 2–3 short bullet lines.
2. `/dashboard/research/`: Add `venue` (`IEEE PECCII`), `year` (`2026`), `doi` (`10.1109/PECCII70991.2026.11662010`), and `publication_type` (`Conference paper`) to QuickTap; add the ICEFronT 2026 paper (`Presented`).
3. `/dashboard/projects/`: Add `tech_stack` tags (activates `/projects/` tag filter chips), `Role`, `Year`, 1-line `Outcome`, and clean 1–2 sentence `short_description`s.
4. `/dashboard/skills/`: Add your full real skills list (currently only 4 entries).
5. `/dashboard/experience/`: Add CGPA, thesis title, and advisor to IUBAT BSc CSE (plus any real experience).
6. `/dashboard/appearance/`: Reset Header Navigation to defaults (`Projects · Research · CV · Contact`) after R3 deploys.

### 11.3 Round 3 Build Order (2 Focused Commits — Step-by-Step with Owner Approval)

- **R3-1 — Live Production Bug Fixes (`P9-1`–`P9-7`):** Unified `global_social_links` across Hero/Footer/`/cv/`/`/contact/`, fix duplicate `/contact/` sentence, dynamic Highlights columns, `Project.clean_summary`, smart Experiments table, smart Timeline heading, updated default nav (`Projects · Research · CV · Contact`), and Title-Case fallback for ALL-CAPS `Hero.name`.
- **R3-2 — Classy Visual Craft Elevation (§11.1):** Warm editorial palette (`#FAFAF9` + `#FFFFFF` / `#0B0D10` + `#12161C`), frosted sticky header, refined Hero & portrait framing, elevated project cards with subtle lift & hover zoom, academic left-accent publications, 2-column pill Skills grid, and polished Footer.


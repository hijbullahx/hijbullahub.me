"""
Single source of truth for all editable visitor-facing defaults (REDESIGN_PLAN.md §6A).
Seeded into the database via `manage.py seed_site_content` and a data migration
using `get_or_create` (never overwriting admin-edited values), and used as runtime
fallbacks by the `{% site_text %}` template tag and "Reset to default" actions.
"""

OWNER_NAME_DEFAULT = "Md. Taher Bin Omar Hijbullah"

SITE_SETTING_DEFAULTS = {
    "site_title": OWNER_NAME_DEFAULT,
    "brand_text": OWNER_NAME_DEFAULT,
    "short_brand_text": "Taher Hijbullah",
    "job_title": "Software Developer · Python & Django",
    "subtitle": "Applied AI & Computer Vision research",
    "summary": (
        "I build production web systems with Python and Django — several running live at IUBAT — "
        "and conduct applied computer-vision research published at IEEE PECCII 2026."
    ),
    "availability": "Open to software engineering roles and research collaboration — Dhaka / Remote.",
    "location": "Dhaka, Bangladesh",
    "meta_description": (
        "Md. Taher Bin Omar Hijbullah — Software Developer (Python & Django) "
        "and Applied AI & Computer Vision researcher."
    ),
    "email": "info@hijbullah.me",
    "default_theme": "system",
    "accent_preset": "teal",
    "accent_custom_hex": "",
    "header_cta_label": "Download CV",
    "header_cta_url": "/cv/",
    "footer_text": OWNER_NAME_DEFAULT,
    "privacy_note": (
        "Privacy note: this site records anonymous page-view counts only — "
        "no tracking cookies or third-party ad scripts."
    ),
    "notify_admin_on_contact": True,
    "send_visitor_autoreply": True,
    "email_signature_title": "Software Developer · Python & Django",
}

ACCENT_PRESETS = {
    "teal": {
        "label": "Teal (Default)",
        "light": "#0F766E",
        "light_fg": "#FFFFFF",
        "dark": "#2DD4BF",
        "dark_fg": "#04201D",
    },
    "blue": {
        "label": "Blue",
        "light": "#1D4ED8",
        "light_fg": "#FFFFFF",
        "dark": "#60A5FA",
        "dark_fg": "#061836",
    },
    "indigo": {
        "label": "Indigo",
        "light": "#4338CA",
        "light_fg": "#FFFFFF",
        "dark": "#818CF8",
        "dark_fg": "#110D3B",
    },
    "emerald": {
        "label": "Emerald",
        "light": "#047857",
        "light_fg": "#FFFFFF",
        "dark": "#34D399",
        "dark_fg": "#032219",
    },
    "slate": {
        "label": "Slate",
        "light": "#334155",
        "light_fg": "#FFFFFF",
        "dark": "#CBD5E1",
        "dark_fg": "#0F172A",
    },
}

SITE_TEXT_DEFAULTS = {
    # Hero actions
    "home.hero.primary_cta": "View projects",
    "home.hero.cv_cta": "Download CV",
    "home.hero.secondary_cta": "Contact",
    # About & Academic sections
    "home.about.currently_heading": "Currently",
    "home.research_interests.heading": "Research interests",
    "home.achievements.heading": "Honors & awards",
    "home.news.heading": "Recent updates",
    "updates.news.heading": "News & milestones",
    "updates.achievements.heading": "Honors, awards & certifications",
    "cv.download_pdf": "Download PDF",
    "cv.print_label": "Print / Save PDF",
    # Contact CTA & page
    "contact.channels_heading": "Direct channels",
    "contact.reply_note": "Best way to reach me is email; I usually reply within two working days.",
    "contact.form.heading": "Send a message",
    "contact.form.submit": "Send message",
    "contact.form.success": "Thank you for reaching out. Your message has been received and I will reply soon.",
    "contact.form.error_required": "Please provide your name, a valid email address, and your message.",
    "contact.form.error_throttled": "Too many submissions in a short time. Please wait a few minutes and try again.",
    # Empty states
    "empty.projects": "No projects published yet.",
    "empty.research": "No research entries published yet.",
    "empty.experiments": "No experiments recorded yet.",
    "empty.experience": "No timeline entries yet.",
    "empty.updates": "No updates published yet.",
    "empty.achievements": "No honors or certifications recorded yet.",
    # Projects detail labels
    "projects.detail.problem_heading": "Problem",
    "projects.detail.built_heading": "What I built",
    "projects.detail.architecture_heading": "Architecture",
    "projects.detail.outcome_heading": "Outcome & impact",
    "projects.detail.gallery_heading": "Screenshots",
    "projects.detail.next_label": "Next project",
    "projects.detail.back_label": "All projects",
    # Research page subheadings
    "research.publications.heading": "Publications",
    "research.ongoing.heading": "Presented, under review & ongoing",
    "research.experiments.heading": "Experiments",
    "research.experiments.intro": "Applied ML and computer vision benchmarks.",
}

PAGE_CONTENT_DEFAULTS = {
    "home": {
        "title": f"{OWNER_NAME_DEFAULT} — Software Developer · Python & Django",
        "meta_description": SITE_SETTING_DEFAULTS["meta_description"],
        "heading": OWNER_NAME_DEFAULT,
        "intro": SITE_SETTING_DEFAULTS["summary"],
    },
    "projects": {
        "title": f"Projects — {OWNER_NAME_DEFAULT}",
        "meta_description": "Selected web systems, Django platforms, and applied AI engineering projects.",
        "heading": "Projects",
        "intro": "Production web systems, university platforms, and applied engineering tools.",
    },
    "research": {
        "title": f"Research — {OWNER_NAME_DEFAULT}",
        "meta_description": "Peer-reviewed publications, presented papers, and applied AI/CV experiments.",
        "heading": "Research & Experiments",
        "intro": "Peer-reviewed publications, ongoing work, and applied computer-vision benchmarks.",
    },
    "updates": {
        "title": f"Updates & Honors — {OWNER_NAME_DEFAULT}",
        "meta_description": "Academic milestones, research announcements, honors, awards, and certifications.",
        "heading": "Updates & Honors",
        "intro": "Academic milestones, research announcements, awards, and certifications.",
    },
    "contact": {
        "title": f"Contact — {OWNER_NAME_DEFAULT}",
        "meta_description": "Get in touch for software engineering roles, research collaboration, or project inquiries.",
        "heading": "Contact",
        "intro": "Best way to reach me is email; I reply within 2 working days.",
    },
    "cv": {
        "title": f"Curriculum Vitae — {OWNER_NAME_DEFAULT}",
        "meta_description": f"Curriculum Vitae of {OWNER_NAME_DEFAULT} — education, research publications, experience, and technical skills.",
        "heading": "Curriculum Vitae",
        "intro": "",
    },
}

HOME_SECTION_DEFAULTS = [
    {
        "key": "hero",
        "eyebrow": "",
        "heading": OWNER_NAME_DEFAULT,
        "intro": SITE_SETTING_DEFAULTS["summary"],
        "cta_label": "View projects",
        "cta_url": "/projects/",
        "is_visible": True,
        "display_order": 0,
        "item_limit": 1,
    },
    {
        "key": "highlights",
        "eyebrow": "",
        "heading": "At a glance",
        "intro": "",
        "cta_label": "",
        "cta_url": "",
        "is_visible": True,
        "display_order": 1,
        "item_limit": 4,
    },
    {
        "key": "news",
        "eyebrow": "",
        "heading": "Recent updates",
        "intro": "",
        "cta_label": "All updates",
        "cta_url": "/updates/",
        "is_visible": True,
        "display_order": 2,
        "item_limit": 5,
    },
    {
        "key": "about",
        "eyebrow": "",
        "heading": "Background & research focus",
        "intro": "",
        "cta_label": "",
        "cta_url": "",
        "is_visible": False,
        "display_order": 3,
        "item_limit": 3,
    },
    {
        "key": "projects",
        "eyebrow": "",
        "heading": "Selected projects",
        "intro": "Systems designed, built, and deployed to production.",
        "cta_label": "All projects",
        "cta_url": "/projects/",
        "is_visible": True,
        "display_order": 4,
        "item_limit": 3,
    },
    {
        "key": "research",
        "eyebrow": "",
        "heading": "Research",
        "intro": "Peer-reviewed papers and ongoing applied AI work.",
        "cta_label": "All research",
        "cta_url": "/research/",
        "is_visible": True,
        "display_order": 5,
        "item_limit": 3,
    },
    {
        "key": "skills",
        "eyebrow": "",
        "heading": "Technical skills",
        "intro": "",
        "cta_label": "",
        "cta_url": "",
        "is_visible": True,
        "display_order": 6,
        "item_limit": 20,
    },
    {
        "key": "timeline",
        "eyebrow": "",
        "heading": "Experience & education",
        "intro": "",
        "cta_label": "",
        "cta_url": "",
        "is_visible": True,
        "display_order": 7,
        "item_limit": 10,
    },
    {
        "key": "achievements",
        "eyebrow": "",
        "heading": "Honors & awards",
        "intro": "",
        "cta_label": "All honors",
        "cta_url": "/updates/#honors",
        "is_visible": True,
        "display_order": 8,
        "item_limit": 8,
    },
    {
        "key": "testimonials",
        "eyebrow": "",
        "heading": "Testimonials",
        "intro": "",
        "cta_label": "",
        "cta_url": "",
        "is_visible": True,
        "display_order": 9,
        "item_limit": 6,
    },
    {
        "key": "contact_cta",
        "eyebrow": "",
        "heading": "Interested in working together?",
        "intro": "Open to software engineering roles, research collaborations, and select freelance systems.",
        "cta_label": "Get in touch",
        "cta_url": "/contact/",
        "is_visible": True,
        "display_order": 10,
        "item_limit": 1,
    },
]

NAV_ITEM_DEFAULTS = [
    {"key": "projects", "label": "Projects", "url_name": "projects", "url": "", "display_order": 0, "is_visible": True},
    {"key": "research", "label": "Research", "url_name": "research", "url": "", "display_order": 1, "is_visible": True},
    {"key": "updates", "label": "Updates", "url_name": "updates", "url": "", "display_order": 2, "is_visible": True},
    {"key": "cv", "label": "CV", "url_name": "cv", "url": "", "display_order": 3, "is_visible": True},
    {"key": "contact", "label": "Contact", "url_name": "contact", "url": "", "display_order": 4, "is_visible": True},
]

HIGHLIGHT_DEFAULTS = [
    {"label": "Peer-reviewed publications", "source": "published_papers", "manual_value": "", "display_order": 0, "is_visible": True},
    {"label": "Systems running live", "source": "live_projects", "manual_value": "", "display_order": 1, "is_visible": True},
    {"label": "Projects built", "source": "total_projects", "manual_value": "", "display_order": 2, "is_visible": True},
    {"label": "BSc CSE, IUBAT", "source": "manual", "manual_value": "2026", "display_order": 3, "is_visible": True},
]

INQUIRY_TYPE_DEFAULTS = [
    {"key": "general", "label": "General", "display_order": 0, "is_active": True, "show_budget_fields": False},
    {"key": "job", "label": "Job opportunity", "display_order": 1, "is_active": True, "show_budget_fields": False},
    {"key": "freelance", "label": "Freelance project", "display_order": 2, "is_active": True, "show_budget_fields": True},
    {"key": "research", "label": "Research collaboration", "display_order": 3, "is_active": True, "show_budget_fields": False},
]

EMAIL_TEMPLATE_DEFAULTS = {
    "contact_general": {
        "subject": "Message received — {owner_name}",
        "body_text": (
            "Hello {name},\n\n"
            "Thanks for reaching out. I received your message and will reply soon.\n\n"
            "Best regards,\n{owner_name}\n{job_title}\n{site_url}"
        ),
        "is_enabled": True,
    },
    "contact_job": {
        "subject": "Thank you for reaching out — {owner_name}",
        "body_text": (
            "Hello {name},\n\n"
            "Thanks for getting in touch regarding an opportunity. I received your note and will review it promptly.\n\n"
            "Best regards,\n{owner_name}\n{job_title}\n{site_url}"
        ),
        "is_enabled": True,
    },
    "contact_freelance": {
        "subject": "Project inquiry received — {owner_name}",
        "body_text": (
            "Hello {name},\n\n"
            "Thanks for your project inquiry. I received your note and will follow up within two working days.\n\n"
            "Best regards,\n{owner_name}\n{job_title}\n{site_url}"
        ),
        "is_enabled": True,
    },
    "contact_research": {
        "subject": "Research inquiry received — {owner_name}",
        "body_text": (
            "Hello {name},\n\n"
            "Thanks for reaching out about research collaboration. I received your message and will reply soon.\n\n"
            "Best regards,\n{owner_name}\n{job_title}\n{site_url}"
        ),
        "is_enabled": True,
    },
}

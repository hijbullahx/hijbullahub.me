from django.db import models

from apps.core.colors import validate_accent_hex
from apps.core.models import TimeStampedModel
from apps.core.validators import validate_pdf_file


class SiteSetting(TimeStampedModel):
    THEME_CHOICES = [
        ("system", "System preference"),
        ("light", "Light"),
        ("dark", "Dark"),
    ]
    ACCENT_PRESET_CHOICES = [
        ("teal", "Teal (Default)"),
        ("blue", "Blue"),
        ("indigo", "Indigo"),
        ("emerald", "Emerald"),
        ("slate", "Slate"),
    ]

    site_title = models.CharField(max_length=120, blank=True, default="")
    brand_text = models.CharField(
        max_length=120,
        blank=True,
        default="Md. Taher Bin Omar Hijbullah",
        help_text="Header brand name (shown when no logo image is uploaded)",
    )
    short_brand_text = models.CharField(
        max_length=60,
        blank=True,
        default="Taher Hijbullah",
        help_text="Compact header brand name shown on narrow mobile screens (< 640px)",
    )
    job_title = models.CharField(
        max_length=120,
        blank=True,
        default="Software Developer · Python & Django",
        help_text="Single consistent role title used across the site, meta tags, and emails",
    )
    subtitle = models.CharField(
        max_length=160,
        blank=True,
        default="Applied AI & Computer Vision research",
    )
    summary = models.CharField(max_length=300, blank=True, default="")
    availability = models.CharField(max_length=200, blank=True, default="")
    location = models.CharField(max_length=120, blank=True, default="Dhaka, Bangladesh")
    research_interests = models.TextField(
        blank=True,
        default="",
        help_text="One research interest per line (shown on Home, Research, and CV)",
    )
    meta_description = models.CharField(max_length=180, blank=True, default="")

    logo_image = models.ImageField(
        upload_to="brand/",
        blank=True,
        null=True,
        help_text="Optional header logo image; if blank, Brand text is displayed",
    )
    favicon_image = models.ImageField(
        upload_to="brand/",
        blank=True,
        null=True,
        help_text="Optional custom favicon; if blank, generated from profile photo",
    )
    cv_file = models.FileField(
        upload_to="cv/",
        blank=True,
        null=True,
        validators=[validate_pdf_file],
        help_text="Upload current CV as a PDF",
    )
    og_image = models.ImageField(
        upload_to="seo/",
        blank=True,
        null=True,
        help_text="Default Open Graph sharing image (1200x630 recommended)",
    )

    default_theme = models.CharField(max_length=10, choices=THEME_CHOICES, default="system")
    accent_preset = models.CharField(max_length=20, choices=ACCENT_PRESET_CHOICES, default="teal")
    accent_custom_hex = models.CharField(
        max_length=7,
        blank=True,
        default="",
        validators=[validate_accent_hex],
        help_text="Optional custom hex colour (e.g. #0F766E); must pass WCAG AA contrast on both themes",
    )

    header_cta_label = models.CharField(max_length=40, blank=True, default="Download CV")
    header_cta_url = models.CharField(max_length=200, blank=True, default="/cv/")
    footer_text = models.CharField(max_length=200, blank=True, default="")
    privacy_note = models.CharField(
        max_length=240,
        blank=True,
        default="Privacy note: this site records anonymous page-view counts only — no tracking cookies or third-party ad scripts.",
    )

    notify_admin_on_contact = models.BooleanField(default=True)
    send_visitor_autoreply = models.BooleanField(default=True)
    email_signature_title = models.CharField(max_length=160, blank=True, default="")

    github_username = models.CharField(max_length=120, blank=True)
    github_url = models.URLField(blank=True, default="")
    linkedin_url = models.URLField(blank=True)
    scholar_url = models.URLField(blank=True, default="")
    orcid_url = models.URLField(blank=True, default="")
    email = models.EmailField(blank=True, default="info@hijbullah.me")

    class Meta:
        verbose_name = "Site Setting"
        verbose_name_plural = "Site Settings"

    @property
    def research_interests_list(self) -> list:
        return [
            line.strip().lstrip("-•* ").strip()
            for line in (self.research_interests or "").splitlines()
            if line.strip()
        ]

    def __str__(self):
        return self.site_title or self.brand_text or self.job_title or "Site Settings"

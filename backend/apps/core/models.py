from django.core.exceptions import ValidationError
from django.db import models
from django.urls import NoReverseMatch, reverse


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class PageVisit(models.Model):
    """
    Records a single portfolio page visit.
    page: short slug, e.g. 'home', 'projects', 'ai-ml', etc.
    """
    page = models.CharField(max_length=80, default="home")
    timestamp = models.DateTimeField(auto_now_add=True)
    referrer = models.CharField(max_length=255, blank=True, default="")
    ip_address = models.CharField(max_length=45, blank=True, default="")
    country = models.CharField(max_length=100, blank=True, default="Unknown")
    city = models.CharField(max_length=100, blank=True, default="")

    class Meta:
        ordering = ["-timestamp"]

    def __str__(self):
        return f"{self.page} @ {self.timestamp:%Y-%m-%d %H:%M} ({self.country})"


class SiteText(TimeStampedModel):
    """Editable copy/labels keyed by dotted path, with fallback in apps/core/defaults.py."""
    key = models.CharField(max_length=100, unique=True, db_index=True)
    value = models.TextField(blank=True, default="")
    description = models.CharField(max_length=200, blank=True, default="")

    class Meta:
        ordering = ["key"]
        verbose_name = "Site Text"
        verbose_name_plural = "Site Texts"

    def __str__(self):
        return self.key


class PageContent(TimeStampedModel):
    """Per-page SEO metadata, heading, and intro paragraph (§6A.2)."""
    PAGE_KEYS = [
        ("home", "Home"),
        ("projects", "Projects"),
        ("research", "Research"),
        ("updates", "Updates & Honors"),
        ("contact", "Contact"),
        ("cv", "Curriculum Vitae"),
    ]

    key = models.CharField(max_length=40, unique=True, choices=PAGE_KEYS)
    title = models.CharField(max_length=120, blank=True, default="")
    meta_description = models.CharField(max_length=155, blank=True, default="")
    og_image = models.ImageField(upload_to="seo/pages/", blank=True, null=True)
    heading = models.CharField(max_length=160, blank=True, default="")
    intro = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["key"]
        verbose_name = "Page Content"
        verbose_name_plural = "Page Contents"

    def __str__(self):
        return self.get_key_display()


class HomeSection(TimeStampedModel):
    """Configurable home page section: heading, intro, CTA, visibility, order, item limit (§6A.2)."""
    SECTION_KEYS = [
        ("hero", "Hero"),
        ("highlights", "Highlights strip"),
        ("news", "News & updates"),
        ("about", "Background & research focus"),
        ("projects", "Selected projects"),
        ("research", "Research"),
        ("skills", "Skills"),
        ("timeline", "Experience & education"),
        ("achievements", "Honors & awards"),
        ("testimonials", "Testimonials"),
        ("contact_cta", "Contact CTA"),
    ]

    key = models.CharField(max_length=40, unique=True, choices=SECTION_KEYS)
    eyebrow = models.CharField(max_length=80, blank=True, default="")
    heading = models.CharField(max_length=160, blank=True, default="")
    intro = models.TextField(blank=True, default="")
    cta_label = models.CharField(max_length=60, blank=True, default="")
    cta_url = models.CharField(max_length=200, blank=True, default="")
    is_visible = models.BooleanField(default=True)
    display_order = models.PositiveSmallIntegerField(default=0)
    item_limit = models.PositiveSmallIntegerField(default=3)

    class Meta:
        ordering = ["display_order", "id"]
        verbose_name = "Home Section"
        verbose_name_plural = "Home Sections"

    def clean(self):
        if self.key == "hero" and not self.is_visible:
            raise ValidationError({"is_visible": "The Hero section cannot be hidden."})

    def save(self, *args, **kwargs):
        if self.key == "hero":
            self.is_visible = True
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.get_key_display()} (#{self.display_order})"


class NavItem(TimeStampedModel):
    """Editable header navigation item (§6A.2)."""
    key = models.CharField(max_length=40, unique=True)
    label = models.CharField(max_length=40)
    url_name = models.CharField(max_length=80, blank=True, default="")
    url = models.CharField(max_length=200, blank=True, default="")
    display_order = models.PositiveSmallIntegerField(default=0)
    is_visible = models.BooleanField(default=True)

    class Meta:
        ordering = ["display_order", "id"]
        verbose_name = "Navigation Item"
        verbose_name_plural = "Navigation Items"

    @property
    def resolved_url(self) -> str:
        if self.url_name:
            try:
                return reverse(self.url_name)
            except NoReverseMatch:
                pass
        return self.url or "/"

    def __str__(self):
        return self.label


class Highlight(TimeStampedModel):
    """Home highlights strip fact: auto-computed from DB or manual value (§6A.2)."""
    SOURCE_CHOICES = [
        ("published_papers", "Published peer-reviewed papers"),
        ("live_projects", "Systems running live"),
        ("total_projects", "Total projects built"),
        ("years_experience", "Years of experience"),
        ("manual", "Manual text value"),
    ]

    label = models.CharField(max_length=120)
    source = models.CharField(max_length=30, choices=SOURCE_CHOICES, default="manual")
    manual_value = models.CharField(max_length=60, blank=True, default="")
    display_order = models.PositiveSmallIntegerField(default=0)
    is_visible = models.BooleanField(default=True)

    class Meta:
        ordering = ["display_order", "id"]
        verbose_name = "Highlight"
        verbose_name_plural = "Highlights"

    def __str__(self):
        return f"{self.label} ({self.get_source_display()})"


class InquiryType(TimeStampedModel):
    """Configurable contact form inquiry options (§6A.2)."""
    key = models.CharField(max_length=30, unique=True)
    label = models.CharField(max_length=80)
    display_order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    show_budget_fields = models.BooleanField(default=False)

    class Meta:
        ordering = ["display_order", "id"]
        verbose_name = "Inquiry Type"
        verbose_name_plural = "Inquiry Types"

    def __str__(self):
        return self.label


class _SafeFormatDict(dict):
    def __missing__(self, key):
        return ""


class EmailTemplate(TimeStampedModel):
    """
    Plain-text auto-reply templates editable from /dashboard/emails/ (§6A.2).
    Uses a fixed safe placeholder allowlist; visitor-typed message text is never echoed.
    """
    ALLOWED_PLACEHOLDERS = ("name", "site_url", "owner_name", "job_title", "contact_email")

    key = models.CharField(max_length=60, unique=True)
    subject = models.CharField(max_length=180)
    body_text = models.TextField()
    is_enabled = models.BooleanField(default=True)

    class Meta:
        ordering = ["key"]
        verbose_name = "Email Template"
        verbose_name_plural = "Email Templates"

    def render_safe(self, context: dict) -> tuple[str, str]:
        safe_ctx = _SafeFormatDict(
            {k: str(context.get(k, "") or "") for k in self.ALLOWED_PLACEHOLDERS}
        )
        rendered_subject = " ".join(self.subject.format_map(safe_ctx).split())[:180]
        rendered_body = self.body_text.format_map(safe_ctx)
        return rendered_subject, rendered_body

    def __str__(self):
        return self.key


class NewsItem(TimeStampedModel):
    """Short dated academic/engineering update shown on the home page when present (§10.2)."""
    date = models.DateField(help_text="Date of the update (e.g. paper acceptance or award)")
    text = models.CharField(max_length=240, help_text="Short factual announcement (one sentence)")
    link_url = models.URLField(blank=True, default="")
    link_label = models.CharField(max_length=40, blank=True, default="")
    is_visible = models.BooleanField(default=True)

    class Meta:
        ordering = ["-date", "-id"]
        verbose_name = "News Update"
        verbose_name_plural = "News Updates"

    def __str__(self):
        return f"{self.date}: {self.text[:60]}"

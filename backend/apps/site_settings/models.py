from django.db import models

from apps.core.models import TimeStampedModel
from apps.core.validators import validate_pdf_file


class SiteSetting(TimeStampedModel):
    site_title = models.CharField(max_length=120, blank=True, default="")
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
    meta_description = models.CharField(max_length=180, blank=True, default="")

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

    github_username = models.CharField(max_length=120, blank=True)
    github_url = models.URLField(blank=True, default="")
    linkedin_url = models.URLField(blank=True)
    scholar_url = models.URLField(blank=True, default="")
    orcid_url = models.URLField(blank=True, default="")
    email = models.EmailField(blank=True, default="info@hijbullah.me")

    class Meta:
        verbose_name = "Site Setting"
        verbose_name_plural = "Site Settings"

    def __str__(self):
        return self.site_title or self.job_title or "Site Settings"

from django.db import models
from django.utils.text import slugify

from apps.core.models import TimeStampedModel


class Tag(TimeStampedModel):
    name = models.CharField(max_length=50, unique=True)
    slug = models.SlugField(max_length=70, unique=True)

    class Meta:
        ordering = ["name"]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Project(TimeStampedModel):
    STATUS_CHOICES = [
        ("live", "Live"),
        ("ongoing", "In development"),
        ("completed", "Completed"),
        ("archived", "Archived"),
    ]

    title = models.CharField(max_length=180)
    slug = models.SlugField(max_length=200, unique=True, blank=True)
    short_description = models.CharField(max_length=300, blank=True)
    full_description = models.TextField(blank=True)
    problem_statement = models.TextField(blank=True)
    architecture_overview = models.TextField(blank=True)
    role = models.CharField(max_length=120, blank=True, default="", help_text="Your role on this project")
    year = models.PositiveSmallIntegerField(null=True, blank=True, help_text="Year built or launched")
    outcome = models.TextField(blank=True, default="", help_text="Measurable outcome or impact")
    tech_stack = models.ManyToManyField(Tag, related_name="projects", blank=True)
    github_link = models.URLField(blank=True)
    live_link = models.URLField(blank=True)
    is_live = models.BooleanField(default=False, help_text="System is currently running live")
    demo_video_url = models.URLField(blank=True)
    research_direction = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="ongoing", db_index=True)
    featured = models.BooleanField(default=False)
    display_order = models.PositiveIntegerField(default=0)
    featured_image = models.ImageField(upload_to="projects/featured/", blank=True, null=True)

    class Meta:
        ordering = ["display_order", "-created_at"]

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.title) or "project"
            slug = base_slug
            counter = 1
            while Project.objects.filter(slug=slug).exclude(id=self.id).exists():
                slug = f"{base_slug}-{counter}"
                counter += 1
            self.slug = slug
        if self.github_link and not self.github_link.startswith(("http://", "https://")):
            self.github_link = f"https://{self.github_link.strip()}"
        if self.live_link and not self.live_link.startswith(("http://", "https://")):
            self.live_link = f"https://{self.live_link.strip()}"
        super().save(*args, **kwargs)

    @property
    def clean_summary(self) -> str:
        """
        Returns a clean, complete-sentence summary without mid-clause truncation (P9-4).
        Handles legacy 300-char hard-sliced short_description rows gracefully.
        """
        import re as _re

        raw = " ".join((self.short_description or self.full_description or "").split())
        if not raw:
            return ""
        if len(raw) <= 220 and raw[-1] in ".!?":
            return raw

        # Prefer cutting at the last complete sentence boundary within 220 chars
        window = raw[:220]
        matches = list(_re.finditer(r"[.!?](?:\s|$)", window))
        if matches and matches[-1].end() >= 45:
            return window[: matches[-1].start() + 1].strip()

        # Otherwise trim cleanly to a word boundary and strip dangling connector words
        trimmed = raw[:180].rsplit(" ", 1)[0].rstrip(" ,;:-—–")
        dangling = {"a", "an", "the", "and", "or", "of", "to", "in", "for", "with", "including", "is", "are", "uses", "built"}
        words = trimmed.split()
        while len(words) > 6 and words[-1].lower().strip(",;:") in dangling:
            words.pop()
        return " ".join(words).rstrip(" ,;:-—–") + "…"

    def __str__(self):
        return self.title


class ProjectImage(TimeStampedModel):
    project = models.ForeignKey(Project, related_name="images", on_delete=models.CASCADE)
    image = models.ImageField(upload_to="projects/images/")
    caption = models.CharField(max_length=220, blank=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"{self.project.title} image"


class ProjectAcquisition(TimeStampedModel):
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("contacted", "Contacted"),
        ("in_negotiation", "In Negotiation"),
        ("accepted", "Accepted"),
        ("rejected", "Rejected"),
    ]

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="acquisition_requests")
    email = models.EmailField()
    phone = models.CharField(max_length=20, blank=True)
    message = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")
    is_read = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Project Acquisition Request"
        verbose_name_plural = "Project Acquisition Requests"

    def __str__(self):
        return f"{self.email} - {self.project.title}"

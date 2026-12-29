from django.db import models

from apps.core.models import TimeStampedModel


class Research(TimeStampedModel):
    STATUS_CHOICES = [
        ("planning", "Planning"),
        ("active", "Active"),
        ("published", "Published"),
    ]
    PUBLICATION_TYPE_CHOICES = [
        ("conference", "Conference paper"),
        ("journal", "Journal article"),
        ("preprint", "Preprint"),
        ("presented", "Presented"),
        ("thesis", "Thesis"),
        ("in-progress", "In progress"),
    ]

    title = models.CharField(max_length=220)
    contributors = models.CharField(max_length=500, blank=True, help_text="Legacy comma-separated contributors")
    authors = models.TextField(blank=True, default="", help_text="Ordered list of authors, one per line")
    venue = models.CharField(max_length=160, blank=True, default="", help_text="e.g. IEEE PECCII, ICEFronT")
    year = models.PositiveSmallIntegerField(null=True, blank=True, help_text="Publication or presentation year")
    doi = models.CharField(max_length=120, blank=True, default="", help_text="e.g. 10.1109/PECCII70991.2026.11662010")
    publication_type = models.CharField(
        max_length=20,
        choices=PUBLICATION_TYPE_CHOICES,
        blank=True,
        default="",
    )
    abstract = models.TextField(blank=True)
    methodology = models.TextField(blank=True)
    technologies = models.TextField(blank=True)
    paper_link = models.URLField(blank=True)
    pdf_upload = models.FileField(upload_to="research/papers/", blank=True, null=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="planning")
    future_scope = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def authors_list(self) -> list:
        if self.authors and self.authors.strip():
            return [line.strip() for line in self.authors.splitlines() if line.strip()]
        if self.contributors and self.contributors.strip():
            return [name.strip() for name in self.contributors.split(",") if name.strip()]
        return []

    @property
    def badge_label(self) -> str:
        parts = []
        venue_year = " ".join(
            p for p in [self.venue.strip(), str(self.year) if self.year else ""] if p
        )
        if venue_year:
            parts.append(venue_year)
        if self.publication_type:
            parts.append(self.get_publication_type_display())
        parts.append(self.get_status_display())
        return " • ".join(parts)

    @property
    def doi_url(self) -> str:
        raw = (self.doi or "").strip()
        if not raw:
            return ""
        if raw.startswith(("http://", "https://")):
            return raw
        return f"https://doi.org/{raw}"

    def save(self, *args, **kwargs):
        if self.paper_link and not self.paper_link.startswith(("http://", "https://")):
            self.paper_link = f"https://{self.paper_link.strip()}"
        super().save(*args, **kwargs)

    def __str__(self):
        return self.title


class ResearchContribution(TimeStampedModel):
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("accepted", "Accepted"),
        ("rejected", "Rejected"),
    ]

    research = models.ForeignKey(Research, on_delete=models.CASCADE, related_name="contribution_requests")
    email = models.EmailField()
    message = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")
    is_read = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Research Contribution Request"
        verbose_name_plural = "Research Contribution Requests"

    def __str__(self):
        return f"{self.email} - {self.research.title}"

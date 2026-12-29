from django.db import models

from apps.core.models import TimeStampedModel


class Experience(TimeStampedModel):
    EMPLOYMENT_TYPE_CHOICES = [
        ("full_time", "Full-time"),
        ("part_time", "Part-time"),
        ("internship", "Internship"),
        ("freelance", "Freelance"),
        ("research", "Research"),
        ("contract", "Contract"),
    ]

    role = models.CharField(max_length=120)
    organization = models.CharField(max_length=150, blank=True, default="")
    location = models.CharField(max_length=160, blank=True, default="")
    employment_type = models.CharField(
        max_length=40,
        choices=EMPLOYMENT_TYPE_CHOICES,
        blank=True,
        default="",
    )
    start_date = models.DateField(blank=True, null=True)
    end_date = models.DateField(blank=True, null=True, help_text="Leave blank if current")
    description = models.TextField(blank=True, default="")
    duration = models.CharField(max_length=100, blank=True, default="", help_text="Optional display override")
    logo = models.ImageField(upload_to="experience/logos/", blank=True, null=True)
    highlight = models.BooleanField(default=False)
    display_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-start_date", "display_order", "-created_at"]

    @property
    def display_period(self) -> str:
        if self.duration and self.duration.strip():
            return self.duration.strip()
        if self.start_date:
            start_str = self.start_date.strftime("%b %Y")
            end_str = self.end_date.strftime("%b %Y") if self.end_date else "Present"
            return f"{start_str} – {end_str}"
        return ""

    def __str__(self):
        return f"{self.role} @ {self.organization}"

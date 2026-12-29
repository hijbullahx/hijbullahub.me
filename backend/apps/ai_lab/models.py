from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.core.models import TimeStampedModel

_METRIC_VALIDATORS = [MinValueValidator(0.0), MaxValueValidator(100.0)]


class AILab(TimeStampedModel):
    STATUS_CHOICES = [
        ("active", "Active"),
        ("paused", "Paused"),
        ("completed", "Completed"),
    ]

    # Project Information
    title = models.CharField(max_length=220, default="Untitled Project", help_text="Project/Experiment Title")
    link = models.URLField(max_length=500, blank=True, help_text="Link to project/paper/demo")
    details = models.TextField(blank=True, help_text="Project description and details")
    
    # Experiment Details
    experiment_title = models.CharField(max_length=220, blank=True)
    model_name = models.CharField(max_length=140, blank=True)
    dataset_name = models.CharField(max_length=140, blank=True)
    dataset_url = models.URLField(max_length=500, blank=True, default="", help_text="Link to dataset")
    
    # Metrics (stored as percentages 0–100)
    accuracy = models.FloatField(blank=True, null=True, validators=_METRIC_VALIDATORS)
    precision = models.FloatField(blank=True, null=True, validators=_METRIC_VALIDATORS)
    recall = models.FloatField(blank=True, null=True, validators=_METRIC_VALIDATORS)
    f1_score = models.FloatField(blank=True, null=True, validators=_METRIC_VALIDATORS)
    confusion_matrix_image = models.ImageField(upload_to="ai_lab/confusion/", blank=True, null=True)
    performance_notes = models.TextField(blank=True)
    metrics = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="active")

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Experiment"
        verbose_name_plural = "Experiments"

    def clean(self):
        errors = {}
        for field_name in ("accuracy", "precision", "recall", "f1_score"):
            val = getattr(self, field_name)
            if val is not None and not (0.0 <= val <= 100.0):
                errors[field_name] = "Metric must be between 0 and 100."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.link and not self.link.startswith(("http://", "https://")):
            self.link = f"https://{self.link.strip()}"
        if self.dataset_url and not self.dataset_url.startswith(("http://", "https://")):
            self.dataset_url = f"https://{self.dataset_url.strip()}"
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.title if self.title else self.experiment_title

from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from apps.projects.models import Project


class StaticViewSitemap(Sitemap):
    changefreq = "weekly"
    priority = 0.8

    def items(self):
        return ["home", "projects", "research", "updates", "contact", "cv"]

    def location(self, item):
        return reverse(item)


class ProjectSitemap(Sitemap):
    changefreq = "monthly"
    priority = 0.7

    def items(self):
        return Project.objects.exclude(slug="").order_by("display_order", "-created_at")

    def location(self, obj):
        return reverse("project_detail", args=[obj.slug])

    def lastmod(self, obj):
        return getattr(obj, "updated_at", None) or getattr(obj, "created_at", None)

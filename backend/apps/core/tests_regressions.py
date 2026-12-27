from pathlib import Path
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient

from apps.core.imap_utils import sanitize_email_html
from apps.projects.models import Project, ProjectAcquisition
from apps.research.models import Research, ResearchContribution
from config import api_router

User = get_user_model()


class P01ApiPrivacyRegressionTests(TestCase):
    """P0-1: Acquisition and research-contribution endpoints must not leak visitor data."""

    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(
            username="admin_p01",
            email="admin@example.com",
            password="StrongPassword!123",
            is_staff=True,
        )
        self.regular_user = User.objects.create_user(
            username="user_p01",
            email="user@example.com",
            password="StrongPassword!123",
            is_staff=False,
        )
        self.project = Project.objects.create(title="Sample Project")
        self.acquisition = ProjectAcquisition.objects.create(
            project=self.project,
            email="visitor@example.com",
            phone="+8801700000000",
            message="Private inquiry message",
        )
        self.research = Research.objects.create(title="Sample Research")
        self.contribution = ResearchContribution.objects.create(
            research=self.research,
            email="researcher@example.com",
            message="Private research note",
        )

    def test_anonymous_get_project_acquisitions_blocked(self):
        list_res = self.client.get("/api/project-acquisitions/")
        self.assertIn(list_res.status_code, (401, 403))
        self.assertNotIn(b"visitor@example.com", list_res.content)

        detail_res = self.client.get(f"/api/project-acquisitions/{self.acquisition.pk}/")
        self.assertIn(detail_res.status_code, (401, 403))
        self.assertNotIn(b"visitor@example.com", detail_res.content)

    def test_anonymous_get_research_contributions_blocked(self):
        list_res = self.client.get("/api/research-contributions/")
        self.assertIn(list_res.status_code, (401, 403))
        self.assertNotIn(b"researcher@example.com", list_res.content)

        detail_res = self.client.get(f"/api/research-contributions/{self.contribution.pk}/")
        self.assertIn(detail_res.status_code, (401, 403))
        self.assertNotIn(b"researcher@example.com", detail_res.content)

    def test_non_staff_user_get_blocked(self):
        self.client.force_authenticate(user=self.regular_user)
        self.assertEqual(self.client.get("/api/project-acquisitions/").status_code, 403)
        self.assertEqual(self.client.get("/api/research-contributions/").status_code, 403)

    def test_admin_can_read_both_endpoints(self):
        self.client.force_authenticate(user=self.admin)
        acq_res = self.client.get("/api/project-acquisitions/")
        self.assertEqual(acq_res.status_code, 200)
        self.assertIn(b"visitor@example.com", acq_res.content)

        res_res = self.client.get("/api/research-contributions/")
        self.assertEqual(res_res.status_code, 200)
        self.assertIn(b"researcher@example.com", res_res.content)

    def test_private_endpoints_not_in_cached_basenames(self):
        self.assertNotIn("research-contributions", api_router._CACHED_BASENAMES)
        self.assertNotIn("contact", api_router._CACHED_BASENAMES)
        self.assertNotIn("project-acquisitions", api_router._CACHED_BASENAMES)


class P02InboxXssRegressionTests(SimpleTestCase):
    """P0-2: Dashboard inbox HTML must be sanitized server-side and rendered in a sandboxed iframe."""

    def test_sanitizer_strips_xss_payloads_and_remote_images(self):
        payload = (
            '<p>Hello <strong>Admin</strong></p>'
            '<img src="https://tracker.evil/pixel.png" onerror="alert(1)" alt="pixel">'
            '<script>fetch("/steal")</script>'
            '<a href="javascript:alert(2)">click</a>'
            '<a href="https://example.com/docs">safe link</a>'
        )
        cleaned = sanitize_email_html(payload)

        self.assertIn("<p>Hello <strong>Admin</strong></p>", cleaned)
        self.assertIn('href="https://example.com/docs"', cleaned)
        self.assertNotIn("onerror", cleaned.lower())
        self.assertNotIn("<script", cleaned.lower())
        self.assertNotIn("fetch(", cleaned)
        self.assertNotIn("javascript:", cleaned.lower())
        self.assertNotIn("tracker.evil", cleaned)

    def test_dashboard_template_uses_sandboxed_iframe_srcdoc(self):
        template_path = Path(settings.BASE_DIR) / "templates" / "dashboard" / "dashboard.html"
        html = template_path.read_text(encoding="utf-8")

        self.assertIn(
            '<iframe id="inbox-detail-body-html" sandbox="" referrerpolicy="no-referrer"',
            html,
        )
        self.assertIn("htmlContainer.srcdoc = msg.html_body;", html)
        self.assertNotIn("htmlContainer.innerHTML = msg.html_body", html)
        self.assertNotIn("allow-scripts", html)
        self.assertNotIn("allow-same-origin", html)


from pathlib import Path
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import Client, SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from apps.ai_lab.models import AILab
from apps.contact.models import Contact, Feedback
from apps.contact.serializers import ContactSerializer, FeedbackSerializer
from apps.hire.models import HireRequest
from apps.hire.serializers import HireRequestSerializer
from apps.projects.views import ProjectAcquisitionViewSet
from apps.research.views import ResearchContributionViewSet
from apps.core.email_utils import (
    send_acquisition_acknowledgment,
    send_contact_custom_reply,
    send_feedback_acknowledgment,
    send_hire_acknowledgment,
    send_proposal_custom_reply,
    send_research_acknowledgment,
    send_transmission_acknowledgment,
)
from apps.core.imap_utils import sanitize_email_html
from apps.projects.models import Project, ProjectAcquisition
from apps.research.models import Research, ResearchContribution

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
        self.assertIn(list_res.status_code, (401, 403, 404))
        self.assertNotIn(b"visitor@example.com", list_res.content)

        detail_res = self.client.get(f"/api/project-acquisitions/{self.acquisition.pk}/")
        self.assertIn(detail_res.status_code, (401, 403, 404))
        self.assertNotIn(b"visitor@example.com", detail_res.content)

    def test_anonymous_get_research_contributions_blocked(self):
        list_res = self.client.get("/api/research-contributions/")
        self.assertIn(list_res.status_code, (401, 403, 404))
        self.assertNotIn(b"researcher@example.com", list_res.content)

        detail_res = self.client.get(f"/api/research-contributions/{self.contribution.pk}/")
        self.assertIn(detail_res.status_code, (401, 403, 404))
        self.assertNotIn(b"researcher@example.com", detail_res.content)

    def test_viewset_permissions_require_admin_for_reads(self):
        from rest_framework.permissions import IsAdminUser

        for viewset_cls in (ProjectAcquisitionViewSet, ResearchContributionViewSet):
            for action_name in ("list", "retrieve", "update", "destroy"):
                vs = viewset_cls()
                vs.action = action_name
                perms = vs.get_permissions()
                self.assertTrue(any(isinstance(p, IsAdminUser) for p in perms))

    def test_private_endpoints_not_in_cached_basenames(self):
        # Legacy DRF api_router.py was removed completely in R2-1
        self.assertFalse((Path(settings.BASE_DIR) / "config" / "api_router.py").exists())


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
        template_path = Path(settings.BASE_DIR) / "templates" / "dashboard" / "messages.html"
        html = template_path.read_text(encoding="utf-8")

        self.assertIn(
            '<iframe id="inbox-detail-body-html" sandbox="" referrerpolicy="no-referrer"',
            html,
        )
        self.assertIn("htmlContainer.srcdoc = msg.html_body;", html)
        self.assertNotIn("htmlContainer.innerHTML = msg.html_body", html)
        self.assertNotIn("allow-scripts", html)
        self.assertNotIn("allow-same-origin", html)


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class P03EmailRelayAndEscapingRegressionTests(TestCase):
    """P0-3: Outgoing HTML emails must escape user input and never echo visitor messages."""

    EVIL = '<a href="https://evil">x</a>'
    EVIL_ESCAPED = '&lt;a href=&quot;https://evil&quot;&gt;x&lt;/a&gt;'

    def _html_body(self, email_message):
        for body, mimetype in email_message.alternatives:
            if mimetype == "text/html":
                return body
        return ""

    def test_contact_acknowledgment_escapes_name_and_does_not_echo_message(self):
        mail.outbox.clear()
        send_transmission_acknowledgment(
            name=self.EVIL,
            email="victim@example.com",
            subject=self.EVIL,
            message=f"Visit {self.EVIL} now",
        )
        self.assertEqual(len(mail.outbox), 2)
        visitor_mail = mail.outbox[0]
        html = self._html_body(visitor_mail)

        self.assertNotIn(self.EVIL, html)
        self.assertIn(self.EVIL_ESCAPED, html)
        self.assertNotIn("Visit ", html)
        self.assertNotIn("Visit ", visitor_mail.body)

    def test_hire_acknowledgment_escapes_name_and_does_not_echo_details(self):
        mail.outbox.clear()
        send_hire_acknowledgment(
            name=self.EVIL,
            email="victim@example.com",
            work_details=f"Scope {self.EVIL}",
            proposed_rate=100.0,
            rate_type="hourly",
            duration=self.EVIL,
            message=f"SecretMsg {self.EVIL}",
        )
        self.assertEqual(len(mail.outbox), 2)
        visitor_mail = mail.outbox[0]
        html = self._html_body(visitor_mail)

        self.assertNotIn(self.EVIL, html)
        self.assertIn(self.EVIL_ESCAPED, html)
        self.assertNotIn("SecretMsg", html)
        self.assertNotIn("Scope ", html)
        self.assertNotIn("SecretMsg", visitor_mail.body)

    def test_acquisition_research_feedback_acknowledgments_escape_and_omit_messages(self):
        mail.outbox.clear()
        send_acquisition_acknowledgment(
            email="victim@example.com",
            phone="123",
            message=f"AcqMsg {self.EVIL}",
            project_title=self.EVIL,
        )
        acq_html = self._html_body(mail.outbox[0])
        self.assertNotIn(self.EVIL, acq_html)
        self.assertIn(self.EVIL_ESCAPED, acq_html)
        self.assertNotIn("AcqMsg", acq_html)

        mail.outbox.clear()
        send_research_acknowledgment(
            email="victim@example.com",
            message=f"ResMsg {self.EVIL}",
            research_title=self.EVIL,
        )
        res_html = self._html_body(mail.outbox[0])
        self.assertNotIn(self.EVIL, res_html)
        self.assertIn(self.EVIL_ESCAPED, res_html)
        self.assertNotIn("ResMsg", res_html)

        mail.outbox.clear()
        send_feedback_acknowledgment(
            name=self.EVIL,
            email="victim@example.com",
            profession="Dev",
            rating=5,
            comment=f"FbMsg {self.EVIL}",
        )
        fb_html = self._html_body(mail.outbox[0])
        self.assertNotIn(self.EVIL, fb_html)
        self.assertIn(self.EVIL_ESCAPED, fb_html)
        self.assertNotIn("FbMsg", fb_html)

    def test_custom_replies_escape_reference_fields(self):
        mail.outbox.clear()
        send_proposal_custom_reply(
            name=self.EVIL,
            to_email="client@example.com",
            subject=f"Re: {self.EVIL}",
            reply_message="Thanks for writing.",
            work_details=self.EVIL,
            rate_info=self.EVIL,
            duration=self.EVIL,
        )
        prop_html = self._html_body(mail.outbox[0])
        self.assertNotIn(self.EVIL, prop_html)
        self.assertIn(self.EVIL_ESCAPED, prop_html)

        mail.outbox.clear()
        send_contact_custom_reply(
            name=self.EVIL,
            to_email="client@example.com",
            subject=f"Re: {self.EVIL}",
            reply_message="Thanks for writing.",
            original_subject=self.EVIL,
            original_message=self.EVIL,
        )
        contact_html = self._html_body(mail.outbox[0])
        self.assertNotIn(self.EVIL, contact_html)
        self.assertIn(self.EVIL_ESCAPED, contact_html)


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class P04ThrottleHoneypotValidationRegressionTests(TestCase):
    """P0-4: Public forms throttle after 5 submits, drop honeypot bots, validate emails; login locks after 5 failures."""

    def setUp(self):
        cache.clear()
        self.http = Client()
        self.admin = User.objects.create_user(
            username="admin_p04",
            email="admin_p04@example.com",
            password="StrongPassword!123",
            is_staff=True,
        )

    def tearDown(self):
        cache.clear()

    def test_contact_honeypot_silently_drops_without_db_or_email(self):
        mail.outbox.clear()
        res = self.http.post(
            reverse("submit_contact"),
            {
                "name": "Bot",
                "email": "bot@example.com",
                "subject": "Spam",
                "message": "Buy now",
                "website": "https://spam.example",
            },
            follow=True,
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(Contact.objects.count(), 0)
        self.assertEqual(len(mail.outbox), 0)

    def test_contact_sixth_submission_is_throttled_and_sends_no_email(self):
        url = reverse("submit_contact")
        for i in range(5):
            mail.outbox.clear()
            res = self.http.post(
                url,
                {
                    "name": f"Visitor {i}",
                    "email": f"v{i}@example.com",
                    "subject": "Hello",
                    "message": "Test message",
                },
            )
            self.assertEqual(res.status_code, 302)
            self.assertEqual(len(mail.outbox), 2)

        self.assertEqual(Contact.objects.count(), 5)

        mail.outbox.clear()
        res = self.http.post(
            url,
            {
                "name": "Visitor 6",
                "email": "v6@example.com",
                "subject": "Hello",
                "message": "Should be throttled",
            },
            follow=True,
        )
        self.assertEqual(Contact.objects.count(), 5)
        self.assertEqual(len(mail.outbox), 0)
        self.assertContains(res, "Too many submissions")

    def test_contact_rejects_invalid_email(self):
        mail.outbox.clear()
        res = self.http.post(
            reverse("submit_contact"),
            {
                "name": "Alice",
                "email": "not-an-email",
                "subject": "Hi",
                "message": "Hello",
            },
            follow=True,
        )
        self.assertEqual(Contact.objects.count(), 0)
        self.assertEqual(len(mail.outbox), 0)
        self.assertContains(res, "valid email address")

    def test_feedback_honeypot_and_invalid_email(self):
        mail.outbox.clear()
        self.http.post(
            reverse("submit_feedback"),
            {"name": "Bot", "comment": "Spam", "website": "http://bot.test"},
        )
        self.assertEqual(Feedback.objects.count(), 0)
        self.assertEqual(len(mail.outbox), 0)

        res = self.http.post(
            reverse("submit_feedback"),
            {"name": "Alice", "email": "bad-email", "comment": "Nice site"},
            follow=True,
        )
        self.assertEqual(Feedback.objects.count(), 0)
        self.assertContains(res, "valid email address")

    def test_dashboard_login_locks_after_five_failed_attempts(self):
        url = reverse("dashboard_login")
        for _ in range(5):
            res = self.http.post(url, {"username": "admin_p04", "password": "wrong"})
            self.assertEqual(res.status_code, 200)
            self.assertContains(res, "Invalid username or password")

        # 6th attempt must be blocked even with the correct password
        res = self.http.post(url, {"username": "admin_p04", "password": "StrongPassword!123"})
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Too many failed login attempts")


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class P05FeedbackModerationAndSerializerRegressionTests(TestCase):
    """P0-5: New feedback is hidden by default, public API hides emails, and privileged fields are read-only."""

    def setUp(self):
        cache.clear()
        self.api = APIClient()
        self.http = Client()

    def tearDown(self):
        cache.clear()

    def test_html_feedback_form_creates_hidden_review(self):
        res = self.http.post(
            reverse("submit_feedback"),
            {
                "name": "Reviewer",
                "email": "rev@example.com",
                "profession": "Engineer",
                "rating": "5",
                "comment": "Great work!",
            },
        )
        self.assertEqual(res.status_code, 302)
        fb = Feedback.objects.get(name="Reviewer")
        self.assertFalse(fb.is_visible)

    def test_feedback_serializer_blocks_privileged_fields_and_hides_email(self):
        serializer = FeedbackSerializer(
            data={
                "name": "Attacker",
                "email": "secret@example.com",
                "rating": 5,
                "comment": "Fake review",
                "is_visible": True,
                "admin_reply": "Official fake reply",
                "display_order": 99,
            }
        )
        self.assertTrue(serializer.is_valid(), serializer.errors)
        fb = serializer.save()
        self.assertFalse(fb.is_visible)
        self.assertIsNone(fb.admin_reply)
        self.assertEqual(fb.display_order, 0)
        self.assertNotIn("email", FeedbackSerializer(fb).data)

    def test_contact_and_hire_serializers_ignore_privileged_fields(self):
        c_ser = ContactSerializer(
            data={
                "name": "Visitor",
                "email": "v@example.com",
                "subject": "Hi",
                "message": "Hello",
                "is_read": True,
                "admin_reply": "Spoofed reply",
                "replied_at": "2026-01-01T00:00:00Z",
            }
        )
        self.assertTrue(c_ser.is_valid(), c_ser.errors)
        c = c_ser.save()
        self.assertFalse(c.is_read)
        self.assertEqual(c.admin_reply, "")
        self.assertIsNone(c.replied_at)

        h_ser = HireRequestSerializer(
            data={
                "name": "Client",
                "email": "c@example.com",
                "work_details": "Build app",
                "proposed_rate": "50.00",
                "rate_type": "hourly",
                "duration": "2 weeks",
                "status": "accepted",
                "is_read": True,
                "admin_reply": "Spoofed hire reply",
                "replied_at": "2026-01-01T00:00:00Z",
            }
        )
        self.assertTrue(h_ser.is_valid(), h_ser.errors)
        h = h_ser.save()
        self.assertEqual(h.status, "new")
        self.assertFalse(h.is_read)
        self.assertEqual(h.admin_reply, "")
        self.assertIsNone(h.replied_at)


class P06LegacyApiRemovedRegressionTests(TestCase):
    """P0-6: Legacy DRF router and JWT endpoints are removed; only analytics and health remain."""

    def setUp(self):
        cache.clear()
        self.api = APIClient()
        self.admin = User.objects.create_user(
            username="admin_p06",
            email="admin_p06@example.com",
            password="StrongPassword!123",
            is_staff=True,
        )

    def tearDown(self):
        cache.clear()

    def test_legacy_api_and_jwt_routes_return_404(self):
        removed_paths = [
            "/api/",
            "/api/token/",
            "/api/token/refresh/",
            "/api/profiles/",
            "/api/education/",
            "/api/feedback/",
            "/api/contact/",
            "/api/hire-requests/",
            "/api/project-acquisitions/",
            "/api/research-contributions/",
        ]
        for path in removed_paths:
            res = self.api.get(path)
            self.assertEqual(res.status_code, 404, f"Expected 404 for {path}, got {res.status_code}")

    def test_active_site_endpoints_still_work(self):
        self.assertEqual(self.api.get("/health/").status_code, 200)
        self.assertEqual(self.api.post("/api/analytics/visit/", {"page": "home"}, format="json").status_code, 200)
        self.assertIn(self.api.get("/api/analytics/summary/").status_code, (401, 403))

        self.api.force_authenticate(user=self.admin)
        self.assertEqual(self.api.get("/api/analytics/summary/").status_code, 200)


class P07ProductionSecurityHeadersRegressionTests(SimpleTestCase):
    """P0-7: Production security headers and clean `manage.py check --deploy`."""

    def test_x_frame_and_referrer_headers_configured(self):
        self.assertEqual(settings.X_FRAME_OPTIONS, "DENY")
        self.assertEqual(settings.SECURE_REFERRER_POLICY, "strict-origin-when-cross-origin")

    def test_deploy_check_has_no_warnings_in_production_mode(self):
        import os
        import subprocess
        import sys

        env = os.environ.copy()
        for k in ("SECURE_SSL_REDIRECT", "SESSION_COOKIE_SECURE", "CSRF_COOKIE_SECURE"):
            env.pop(k, None)
        env.update(
            {
                "DEBUG": "False",
                "USE_SQLITE": "True",
                "SECRET_KEY": "a-long-random-test-secret-key-with-over-50-characters-1234567890!@#",
                "ALLOWED_HOSTS": "hijbullah.me",
            }
        )
        result = subprocess.run(
            [sys.executable, "manage.py", "check", "--deploy"],
            cwd=str(settings.BASE_DIR),
            env=env,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn("System check identified no issues", result.stdout + result.stderr)


class P08LogoutPostAndLoginHandlingRegressionTests(TestCase):
    """P0-8: Logout requires POST; login does not strip passwords and validates next URLs."""

    def setUp(self):
        cache.clear()
        self.http = Client()
        self.spaced_password = "  Spaced Password 123  "
        self.admin = User.objects.create_user(
            username="admin_p08",
            email="admin_p08@example.com",
            password=self.spaced_password,
            is_staff=True,
        )

    def tearDown(self):
        cache.clear()

    def test_logout_rejects_get_and_accepts_post(self):
        self.http.force_login(self.admin)
        get_res = self.http.get(reverse("dashboard_logout"))
        self.assertEqual(get_res.status_code, 405)

        post_res = self.http.post(reverse("dashboard_logout"))
        self.assertEqual(post_res.status_code, 302)
        self.assertRedirects(post_res, reverse("dashboard_login"))

    def test_login_preserves_password_spaces(self):
        res = self.http.post(
            reverse("dashboard_login"),
            {"username": "admin_p08", "password": self.spaced_password},
        )
        self.assertEqual(res.status_code, 302)
        self.assertRedirects(res, reverse("dashboard"))

    def test_login_honors_safe_next_and_blocks_external_next(self):
        safe_res = self.http.post(
            reverse("dashboard_login"),
            {"username": "admin_p08", "password": self.spaced_password, "next": "/projects/"},
        )
        self.assertRedirects(safe_res, "/projects/")

        self.http.post(reverse("dashboard_logout"))
        evil_res = self.http.post(
            reverse("dashboard_login"),
            {"username": "admin_p08", "password": self.spaced_password, "next": "https://evil.example/phish"},
        )
        self.assertRedirects(evil_res, reverse("dashboard"))


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class P11EmailSubjectNewlineRegressionTests(TestCase):
    """P1-1: Multiline user input must never raise BadHeaderError or inject newlines into subjects."""

    def test_multiline_hire_work_details_delivers_admin_alert(self):
        mail.outbox.clear()
        send_hire_acknowledgment(
            name="Jane\r\nDoe",
            email="jane@example.com",
            work_details="Line 1: Build API\nLine 2: Deploy to cPanel\r\nLine 3: Extra",
            proposed_rate=500.0,
            rate_type="task",
            duration="2 weeks",
            message="Details here",
        )
        self.assertEqual(len(mail.outbox), 2)
        admin_mail = mail.outbox[1]
        self.assertNotIn("\n", admin_mail.subject)
        self.assertNotIn("\r", admin_mail.subject)
        self.assertNotIn("Line 1", admin_mail.subject)
        self.assertIn("Jane Doe", admin_mail.subject)

    def test_multiline_contact_subject_and_name_are_sanitized(self):
        mail.outbox.clear()
        send_transmission_acknowledgment(
            name="Alice\nSmith",
            email="alice@example.com",
            subject="Line A\r\nBcc: evil@example.com\n" + ("x" * 120),
            message="Hello",
        )
        self.assertEqual(len(mail.outbox), 2)
        for msg in mail.outbox:
            self.assertNotIn("\n", msg.subject)
            self.assertNotIn("\r", msg.subject)


class P13ResearchBadgeDataDrivenRegressionTests(TestCase):
    """P1-3: Research badges must come from model fields, never hardcoded 'IEEE'."""

    def test_published_paper_renders_its_own_venue_and_doi_not_hardcoded_ieee(self):
        paper = Research.objects.create(
            title="Attention-Guided YOLOv11 for Traffic Detection",
            venue="ICEFronT",
            year=2026,
            doi="10.1000/test-doi-2026",
            publication_type="conference",
            status="published",
        )
        self.assertEqual(paper.badge_label, "ICEFronT 2026 • Conference paper • Published")
        self.assertEqual(paper.doi_url, "https://doi.org/10.1000/test-doi-2026")

        http = Client()
        res_page = http.get(reverse("research"))
        self.assertEqual(res_page.status_code, 200)
        self.assertContains(res_page, "ICEFronT 2026 • Conference paper • Published")
        self.assertContains(res_page, "https://doi.org/10.1000/test-doi-2026")
        self.assertNotContains(res_page, "IEEE • PECCII")

        home_page = http.get(reverse("home"))
        self.assertEqual(home_page.status_code, 200)
        self.assertContains(home_page, "ICEFronT 2026 • Conference paper • Published")
        self.assertNotContains(home_page, "IEEE &bull; Published")


class P14AiLabMetricsRegressionTests(TestCase):
    """P1-4: AI Lab metrics validate 0–100 on save, display 0.0, and format with floatformat:1."""

    def test_metrics_out_of_range_raise_validation_error(self):
        from django.core.exceptions import ValidationError

        with self.assertRaises(ValidationError):
            AILab.objects.create(title="Bad High", accuracy=105.0)

        with self.assertRaises(ValidationError):
            AILab.objects.create(title="Bad Low", f1_score=-1.0)

    def test_zero_and_float_metrics_render_properly_on_research_experiments(self):
        AILab.objects.create(
            title="Zero And Decimal Model",
            accuracy=0.0,
            f1_score=93.34,
            precision=88.88,
            recall=0.0,
        )
        http = Client()

        res = http.get(reverse("research"))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "0.0%")
        self.assertContains(res, "93.3%")
        self.assertContains(res, "88.9%")


class P15HomeStatsExactNumbersRegressionTests(TestCase):
    """P1-5: Homepage highlights show exact DB numbers without '+' and omit 'Core Technologies'."""

    def test_home_stats_omit_plus_and_core_technologies(self):
        from apps.skills.models import Skill

        Project.objects.create(title="Stats Project")
        Skill.objects.create(name="Python", category="backend", level=90)

        res = Client().get(reverse("home"))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Projects built")
        self.assertNotContains(res, "Core Technologies")
        self.assertNotContains(res, '<span class="text-teal-600 dark:text-teal-400 text-sm font-mono">+</span>')


class P16SkillPluralizationRegressionTests(TestCase):
    """P1-6 & §5.1: Skills render as clean grouped text lists with no '1 items' or level bars."""

    def test_skill_group_renders_clean_text_lists_without_1_items(self):
        from apps.skills.models import Skill

        Skill.objects.create(name="Python", category="Languages", level=90)
        Skill.objects.create(name="Django", category="Backend", level=90)
        Skill.objects.create(name="DRF", category="Backend", level=85)

        res = Client().get(reverse("home"))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Languages")
        self.assertContains(res, "Python")
        self.assertContains(res, "DRF")
        self.assertContains(res, "Django")
        self.assertNotContains(res, "1 items")
        self.assertNotContains(res, "90%")


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class P12DashboardHireReplySubjectRegressionTests(TestCase):
    """P1-2: Default hire-reply subject uses 'Re: Your project inquiry' + first 60 single-line chars."""

    def setUp(self):
        self.http = Client()
        self.admin = User.objects.create_user(
            username="admin_p12",
            email="admin_p12@example.com",
            password="StrongPassword!123",
            is_staff=True,
        )
        self.http.force_login(self.admin)

    def test_default_hire_reply_subject_is_single_line_and_truncated(self):
        long_scope = "Build a Django\nportfolio platform\r\n" + ("with extra requirements " * 5)
        hire = HireRequest.objects.create(
            name="Client",
            email="client@example.com",
            work_details=long_scope,
            proposed_rate=100,
            rate_type="hourly",
            duration="2 weeks",
        )
        mail.outbox.clear()
        res = self.http.post(
            reverse("dashboard_reply_hire", args=[hire.id]),
            {"subject": "", "message": "Happy to discuss this project."},
        )
        self.assertEqual(res.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        subj = mail.outbox[0].subject
        expected_summary = " ".join(long_scope.split())[:60]
        self.assertEqual(subj, f"Re: Your project inquiry - {expected_summary}")
        self.assertNotIn("\n", subj)
        self.assertNotIn("\r", subj)


class P17EducationDescriptionRegressionTests(TestCase):
    """P1-7: Education.description field exists and renders in home education modal."""

    def test_education_description_renders_on_home(self):
        from apps.education.models import Education

        Education.objects.create(
            degree_name="BSc in CSE",
            institution_name="IUBAT",
            description="Thesis on attention-guided computer vision.",
            is_active=True,
        )
        res = Client().get(reverse("home"))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Thesis on attention-guided computer vision.")


class P113ProjectFilterActiveClassRegressionTests(TestCase):
    """P1-13: Project filters toggle a single is-active class instead of mismatched dark-only Tailwind classes."""

    def test_project_filter_template_js_and_css_use_is_active(self):
        Project.objects.create(title="Filter Sample")
        res = Client().get(reverse("projects"))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'data-category="All" class="project-filter-btn is-active')
        self.assertNotContains(res, "active bg-teal-600")

        js = (Path(settings.BASE_DIR) / "static" / "js" / "main.js").read_text(encoding="utf-8")
        self.assertIn('btn.classList.add("is-active")', js)
        self.assertNotIn('b.classList.remove("active", "bg-teal-500"', js)

        css = (Path(settings.BASE_DIR) / "static" / "css" / "site.css").read_text(encoding="utf-8")
        self.assertIn(".project-filter-btn.is-active", css)


class P114HeroPhotoSizeClassRegressionTests(SimpleTestCase):
    """P1-14 & §5.1: Hero profile frame uses valid 280-320px Tailwind classes and explicit width/height."""

    def test_home_template_uses_valid_lg_photo_size(self):
        html = (Path(settings.BASE_DIR) / "templates" / "home.html").read_text(encoding="utf-8")
        self.assertNotIn("lg:w-88", html)
        self.assertNotIn("lg:h-88", html)
        self.assertIn("sm:w-72 sm:h-72 lg:w-80 lg:h-80", html)
        self.assertIn('width="320"', html)
        self.assertIn('height="320"', html)


class P120SiteSettingSoundFieldsRemovedRegressionTests(TestCase):
    """P1-20: Unused sound fields and RawMediaCloudinaryStorage removed from SiteSetting."""

    def test_site_setting_has_no_sound_fields_and_saves_cleanly(self):
        from apps.site_settings.models import SiteSetting

        field_names = {f.name for f in SiteSetting._meta.get_fields()}
        for removed in ("sounds_enabled", "click_sound", "click_sound_volume", "empty_click_sound", "empty_click_sound_volume"):
            self.assertNotIn(removed, field_names)

        setting = SiteSetting.objects.create(site_title="Test Site", email="info@hijbullah.me")
        self.assertEqual(setting.site_title, "Test Site")


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class P18AndP19HireRedirectRateTypeCurrencyRegressionTests(TestCase):
    """P1-8 & P1-9: Hire form redirects safely to next/referer, validates rate_type, and supports USD/BDT currency."""

    def setUp(self):
        cache.clear()
        self.http = Client()

    def tearDown(self):
        cache.clear()

    def test_hire_submit_redirects_to_safe_next_and_referer_but_blocks_external(self):
        payload = {
            "name": "Client One",
            "email": "c1@example.com",
            "work_details": "Build portfolio API",
            "proposed_rate": "5000",
            "currency": "BDT",
            "rate_type": "task",
            "duration": "2 weeks",
            "next": "/contact/",
        }
        res = self.http.post(reverse("submit_hire_request"), payload)
        self.assertRedirects(res, "/contact/")

        # Fallback to referer when next is omitted
        payload.pop("next")
        payload["email"] = "c2@example.com"
        res_ref = self.http.post(
            reverse("submit_hire_request"),
            payload,
            HTTP_REFERER="http://testserver/contact/",
        )
        self.assertEqual(res_ref.status_code, 302)
        self.assertTrue(res_ref.url.endswith("/contact/"))

        # Block external next URL
        payload["next"] = "https://evil.example/steal"
        payload["email"] = "c3@example.com"
        res_evil = self.http.post(reverse("submit_hire_request"), payload)
        self.assertRedirects(res_evil, reverse("home"))

    def test_hire_validates_rate_type_and_currency_and_formats_bdt_in_email(self):
        mail.outbox.clear()
        bad_res = self.http.post(
            reverse("submit_hire_request"),
            {
                "name": "Bad Rate",
                "email": "bad@example.com",
                "work_details": "Test",
                "proposed_rate": "100",
                "currency": "USD",
                "rate_type": "invalid_choice",
                "duration": "1 week",
                "next": "/contact/",
            },
            follow=True,
        )
        self.assertEqual(HireRequest.objects.count(), 0)
        self.assertContains(bad_res, "valid rate type")

        mail.outbox.clear()
        ok_res = self.http.post(
            reverse("submit_hire_request"),
            {
                "name": "Local Client",
                "email": "local@example.com",
                "work_details": "University web portal",
                "proposed_rate": "25000",
                "currency": "BDT",
                "rate_type": "task",
                "duration": "3 weeks",
                "next": "/contact/",
            },
        )
        self.assertRedirects(ok_res, "/contact/")
        hire = HireRequest.objects.get(email="local@example.com")
        self.assertEqual(hire.currency, "BDT")
        self.assertIn("৳25,000.00 BDT", hire.formatted_rate)
        self.assertEqual(len(mail.outbox), 2)
        self.assertIn("৳25,000.00 BDT", mail.outbox[1].body)
        self.assertNotIn("$25,000.00", mail.outbox[1].body)


class P110AndP111DashboardModelFormsAndProjectTagsRegressionTests(TestCase):
    """P1-10 & P1-11: Dashboard ModelForms reject invalid choices/duplicates/dates gracefully; project tech_stack supports add & clear."""

    def setUp(self):
        self.http = Client()
        self.admin = User.objects.create_user(
            username="admin_p110",
            email="admin_p110@example.com",
            password="StrongPassword!123",
            is_staff=True,
        )
        self.http.force_login(self.admin)

    def test_duplicate_skill_and_out_of_range_level_return_error_not_500(self):
        from apps.skills.models import Skill

        Skill.objects.create(name="Python", category="Backend", level=90)

        dup_res = self.http.post(
            reverse("dashboard_add_skill"),
            {"name": "Python", "category": "Backend", "level": "85"},
            follow=True,
        )
        self.assertEqual(dup_res.status_code, 200)
        self.assertEqual(Skill.objects.filter(name="Python", category="Backend").count(), 1)
        self.assertTrue(any("already exists" in str(m) for m in dup_res.context["messages"]))

        bad_lvl = self.http.post(
            reverse("dashboard_add_skill"),
            {"name": "Rust", "category": "Languages", "level": "250"},
            follow=True,
        )
        self.assertEqual(bad_lvl.status_code, 200)
        self.assertFalse(Skill.objects.filter(name="Rust").exists())
        self.assertTrue(any("100" in str(m) for m in bad_lvl.context["messages"]))

    def test_invalid_project_status_and_invalid_education_date_rejected_not_500(self):
        from apps.education.models import Education

        bad_proj = self.http.post(
            reverse("dashboard_add_project"),
            {"title": "Invalid Status Project", "status": "bogus_status"},
            follow=True,
        )
        self.assertEqual(bad_proj.status_code, 200)
        self.assertFalse(Project.objects.filter(title="Invalid Status Project").exists())

        bad_edu = self.http.post(
            reverse("dashboard_add_education"),
            {
                "degree_name": "BSc",
                "institution_name": "IUBAT",
                "start_date": "not-a-valid-date",
            },
            follow=True,
        )
        self.assertEqual(bad_edu.status_code, 200)
        self.assertFalse(Education.objects.filter(degree_name="BSc").exists())

    def test_project_tech_stack_added_on_create_and_cleared_on_empty_edit(self):
        add_res = self.http.post(
            reverse("dashboard_add_project"),
            {
                "title": "Tagged System",
                "status": "completed",
                "tech_stack": "Python, Django, MySQL",
            },
        )
        self.assertEqual(add_res.status_code, 302)
        proj = Project.objects.get(title="Tagged System")
        self.assertEqual(set(proj.tech_stack.values_list("name", flat=True)), {"Python", "Django", "MySQL"})

        # Clear tags by sending empty tech_stack string
        edit_res = self.http.post(
            reverse("dashboard_edit_project", args=[proj.id]),
            {
                "title": "Tagged System",
                "status": "completed",
                "tech_stack": "",
            },
        )
        self.assertEqual(edit_res.status_code, 302)
        proj.refresh_from_db()
        self.assertEqual(proj.tech_stack.count(), 0)


class P112ImageLimitAndWebpResizeRegressionTests(TestCase):
    """P1-12: Unified 2 MB image limit, auto-resize to <=1600px WebP, and no 100 KB / tinyjpg UI limit."""

    def test_optimize_uploaded_image_resizes_wide_png_to_1600px_webp(self):
        import io
        from PIL import Image
        from django.core.files.uploadedfile import SimpleUploadedFile
        from apps.core.validators import optimize_uploaded_image

        buf = io.BytesIO()
        Image.new("RGB", (2400, 1200), color="teal").save(buf, format="PNG")
        uploaded = SimpleUploadedFile("banner.png", buf.getvalue(), content_type="image/png")

        optimized = optimize_uploaded_image(uploaded)
        self.assertTrue(optimized.name.endswith(".webp"))
        self.assertEqual(optimized.content_type, "image/webp")

        with Image.open(optimized) as img:
            self.assertEqual(img.format, "WEBP")
            self.assertEqual(img.size, (1600, 800))

    def test_dashboard_image_upload_saves_webp_and_template_uses_2mb(self):
        import io
        from PIL import Image
        from django.core.files.uploadedfile import SimpleUploadedFile
        from apps.hero.models import Hero

        admin = User.objects.create_user(
            username="admin_p112",
            email="admin_p112@example.com",
            password="StrongPassword!123",
            is_staff=True,
        )
        hero = Hero.objects.create(name="Hero", is_active=True)

        buf = io.BytesIO()
        Image.new("RGB", (2000, 1000), color="navy").save(buf, format="PNG")
        uploaded = SimpleUploadedFile("portrait.png", buf.getvalue(), content_type="image/png")

        http = Client()
        http.force_login(admin)
        res = http.post(reverse("dashboard_update_hero"), {"name": "Hero", "profile_image": uploaded})
        self.assertEqual(res.status_code, 302)
        hero.refresh_from_db()
        self.assertTrue(hero.profile_image.name.endswith(".webp"))

        html = (Path(settings.BASE_DIR) / "templates" / "dashboard" / "base_dashboard.html").read_text(encoding="utf-8")
        self.assertNotIn("100 KB", html)
        self.assertNotIn("tinyjpg.com", html)
        self.assertIn("2 * 1024 * 1024", html)
        self.assertEqual(settings.MAX_IMAGE_UPLOAD_SIZE, 2 * 1024 * 1024)


class P115ToP119ImapAndInboxEndpointsRegressionTests(TestCase):
    """P1-15 through P1-19: Server-side IMAP search + single batch fetch, UID EXPUNGE / Trash fallback, clean docstring, safe limit & attachment headers."""

    def setUp(self):
        self.http = Client()
        self.admin = User.objects.create_user(
            username="admin_p115",
            email="admin_p115@example.com",
            password="StrongPassword!123",
            is_staff=True,
        )
        self.http.force_login(self.admin)

    def test_imap_search_uses_server_or_query_and_single_batch_uid_fetch(self):
        from unittest.mock import MagicMock, patch
        from apps.core.imap_utils import fetch_inbox_messages

        mock_client = MagicMock()
        mock_client.select.return_value = ("OK", [b"2"])

        header_10 = b"Subject: Old Match\r\nFrom: Alice <alice@example.com>\r\nDate: Mon, 01 Dec 2026 10:00:00 +0000\r\nContent-Type: text/plain\r\n\r\n"
        header_20 = b"Subject: Newer Match\r\nFrom: Bob <bob@example.com>\r\nDate: Tue, 02 Dec 2026 12:00:00 +0000\r\nContent-Type: text/plain\r\n\r\n"

        def fake_uid(cmd, *args):
            if cmd == "search":
                return ("OK", [b"10 20"])
            if cmd == "fetch":
                return (
                    "OK",
                    [
                        (b"1 (UID 10 FLAGS (\\Seen) BODY[HEADER.FIELDS (SUBJECT FROM TO DATE CONTENT-TYPE)] {100}", header_10),
                        b")",
                        (b"2 (UID 20 FLAGS () BODY[HEADER.FIELDS (SUBJECT FROM TO DATE CONTENT-TYPE)] {100}", header_20),
                        b")",
                    ],
                )
            return ("NO", [])

        mock_client.uid.side_effect = fake_uid

        with patch("apps.core.imap_utils.get_imap_client", return_value=mock_client):
            result = fetch_inbox_messages(limit=25, search_term="Match")

        self.assertTrue(result["success"])
        self.assertEqual([m["uid"] for m in result["messages"]], ["20", "10"])
        self.assertTrue(result["messages"][0]["is_unread"])
        self.assertFalse(result["messages"][1]["is_unread"])

        search_calls = [c for c in mock_client.uid.call_args_list if c.args[0] == "search"]
        fetch_calls = [c for c in mock_client.uid.call_args_list if c.args[0] == "fetch"]
        self.assertEqual(len(search_calls), 1)
        self.assertEqual(search_calls[0].args, ("search", None, "OR", "FROM", '"Match"', "SUBJECT", '"Match"'))
        # Must fetch all UIDs in a single IMAP round-trip
        self.assertEqual(len(fetch_calls), 1)
        self.assertEqual(fetch_calls[0].args[1], b"10,20")

    def test_delete_uses_uid_expunge_with_uidplus_and_moves_to_trash_without_global_expunge(self):
        from unittest.mock import MagicMock, patch
        from apps.core.imap_utils import delete_inbox_message

        # Case 1: UIDPLUS supported
        c_uidplus = MagicMock()
        c_uidplus.capabilities = ("IMAP4REV1", "UIDPLUS")
        c_uidplus.uid.return_value = ("OK", [b""])
        with patch("apps.core.imap_utils.get_imap_client", return_value=c_uidplus):
            res1 = delete_inbox_message("42")
        self.assertTrue(res1["success"])
        self.assertEqual(res1["method"], "uid_expunge")
        c_uidplus.expunge.assert_not_called()
        c_uidplus.uid.assert_any_call("expunge", b"42")

        # Case 2: No UIDPLUS -> move to Trash, never global expunge
        c_no_uidplus = MagicMock()
        c_no_uidplus.capabilities = ("IMAP4REV1", "MOVE")
        c_no_uidplus.uid.return_value = ("OK", [b""])
        with patch("apps.core.imap_utils.get_imap_client", return_value=c_no_uidplus):
            res2 = delete_inbox_message("99")
        self.assertTrue(res2["success"])
        self.assertEqual(res2["method"], "move_trash")
        c_no_uidplus.expunge.assert_not_called()

    def test_imap_utils_compiles_without_syntax_warning(self):
        import warnings

        source = (Path(settings.BASE_DIR) / "apps" / "core" / "imap_utils.py").read_text(encoding="utf-8")
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", SyntaxWarning)
            compile(source, "imap_utils.py", "exec")
        self.assertEqual([w for w in caught if issubclass(w.category, SyntaxWarning)], [])

    def test_inbox_list_handles_invalid_limit_without_500(self):
        from unittest.mock import patch

        with patch("apps.core.imap_utils.fetch_inbox_messages") as mock_fetch:
            mock_fetch.return_value = {"success": True, "total": 0, "mailbox": "info@hijbullah.me", "messages": [], "error": None}
            res = self.http.get(reverse("dashboard_inbox_list") + "?limit=notanumber")
            self.assertEqual(res.status_code, 200)
            mock_fetch.assert_called_once_with(limit=25, search_term="")

    def test_inbox_attachment_safely_encodes_filename_header(self):
        from unittest.mock import patch

        weird_name = 'report "2026"\r\nX-Injected: evil.pdf'
        with patch("apps.core.imap_utils.fetch_attachment_content", return_value=(weird_name, b"%PDF-1.4\n", "application/pdf")):
            res = self.http.get(reverse("dashboard_inbox_attachment", args=["12", 0]))
            self.assertEqual(res.status_code, 200)
            disp = res["Content-Disposition"]
            self.assertTrue(disp.startswith("attachment;"))
            self.assertNotIn("\r", disp)
            self.assertNotIn("\n", disp)


class P121AndP122DashboardCrudAndTimezoneRegressionTests(TestCase):
    """P1-21 & P1-22: AI Lab edit, Research edit, Achievements CRUD, and Asia/Dhaka timezone analytics."""

    def setUp(self):
        self.http = Client()
        self.admin = User.objects.create_user(
            username="admin_p121",
            email="admin_p121@example.com",
            password="StrongPassword!123",
            is_staff=True,
        )
        self.http.force_login(self.admin)

    def test_ai_lab_and_research_edit_and_achievements_crud(self):
        from apps.achievements.models import Achievement

        # Edit AI Lab
        ai = AILab.objects.create(title="Old Model", accuracy=80.0)
        res_ai = self.http.post(
            reverse("dashboard_edit_ai_lab", args=[ai.id]),
            {"title": "YOLOv11 Attention", "model_name": "YOLOv11", "accuracy": "93.5", "status": "completed"},
        )
        self.assertEqual(res_ai.status_code, 302)
        ai.refresh_from_db()
        self.assertEqual(ai.title, "YOLOv11 Attention")
        self.assertEqual(ai.accuracy, 93.5)
        self.assertEqual(ai.status, "completed")

        # Edit Research (including venue, year, doi, publication_type)
        paper = Research.objects.create(title="Draft Paper", status="planning")
        res_r = self.http.post(
            reverse("dashboard_edit_research", args=[paper.id]),
            {
                "title": "Updated Paper",
                "venue": "ICEFronT",
                "year": "2026",
                "doi": "10.1000/abc",
                "publication_type": "presented",
                "status": "published",
            },
        )
        self.assertEqual(res_r.status_code, 302)
        paper.refresh_from_db()
        self.assertEqual(paper.title, "Updated Paper")
        self.assertEqual(paper.venue, "ICEFronT")
        self.assertEqual(paper.year, 2026)

        # Achievements Add -> Edit -> Delete
        add_ach = self.http.post(
            reverse("dashboard_add_achievement"),
            {"title": "Dean's Award", "issuer": "IUBAT", "date": "2026-05-01"},
        )
        self.assertEqual(add_ach.status_code, 302)
        ach = Achievement.objects.get(title="Dean's Award")

        edit_ach = self.http.post(
            reverse("dashboard_edit_achievement", args=[ach.id]),
            {"title": "Dean's Honors Award", "issuer": "IUBAT CSE", "date": "2026-05-15"},
        )
        self.assertEqual(edit_ach.status_code, 302)
        ach.refresh_from_db()
        self.assertEqual(ach.title, "Dean's Honors Award")

        del_ach = self.http.post(reverse("dashboard_delete_achievement", args=[ach.id]))
        self.assertEqual(del_ach.status_code, 302)
        self.assertFalse(Achievement.objects.filter(id=ach.id).exists())

    def test_timezone_is_asia_dhaka_and_dashboard_analytics_work_in_local_time(self):
        from apps.core.models import PageVisit

        self.assertEqual(settings.TIME_ZONE, "Asia/Dhaka")
        PageVisit.objects.create(page="/", country="Bangladesh")

        res = self.http.get(reverse("dashboard"))
        self.assertEqual(res.status_code, 200)
        analytics = res.context["analytics"]
        self.assertEqual(analytics["today_page_views"], 1)
        self.assertEqual(analytics["peak_day_count"], 1)
        self.assertEqual(len(analytics["daily_trend"]), 14)


class R1FoundationDesignSystemRegressionTests(TestCase):
    """Redesign Step 1: Compiled Tailwind CSS, self-hosted WOFF2 fonts, no CDN/main.css, accessible base.html, component partials."""

    def test_compiled_css_exists_under_budget_and_main_css_deleted(self):
        import gzip

        site_css = Path(settings.BASE_DIR) / "static" / "css" / "site.css"
        main_css = Path(settings.BASE_DIR) / "static" / "css" / "main.css"

        self.assertTrue(site_css.exists(), "Compiled static/css/site.css must exist")
        self.assertFalse(main_css.exists(), "Legacy static/css/main.css must be deleted")

        raw = site_css.read_bytes()
        gz_size = len(gzip.compress(raw))
        self.assertGreater(len(raw), 1000)
        self.assertLess(gz_size, 30 * 1024, f"Gzipped CSS ({gz_size} B) exceeds 30 KB budget")

    def test_self_hosted_woff2_fonts_and_component_partials_exist(self):
        fonts_dir = Path(settings.BASE_DIR) / "static" / "fonts"
        for font_name in ("inter-var-latin.woff2", "jetbrains-mono-var-latin.woff2"):
            font_path = fonts_dir / font_name
            self.assertTrue(font_path.exists(), f"Missing font {font_name}")
            self.assertEqual(font_path.read_bytes()[:4], b"wOF2")

        components_dir = Path(settings.BASE_DIR) / "templates" / "components"
        expected_partials = (
            "button.html",
            "card_project.html",
            "publication_item.html",
            "section_header.html",
            "tag.html",
            "timeline_item.html",
            "form_field.html",
            "empty_state.html",
            "icon.html",
        )
        for partial in expected_partials:
            self.assertTrue((components_dir / partial).exists(), f"Missing component partial {partial}")

    def test_all_public_and_auth_pages_render_without_cdn_scripts_and_with_a11y_landmarks(self):
        http = Client()
        for url_name in ("home", "projects", "research", "contact", "dashboard_login"):
            res = http.get(reverse(url_name))
            self.assertEqual(res.status_code, 200, f"{url_name} returned {res.status_code}")
            html = res.content.decode("utf-8")
            self.assertNotIn("cdn.tailwindcss.com", html)
            self.assertNotIn("fonts.googleapis.com", html)
            self.assertNotIn("main.css", html)
            self.assertIn("/static/css/site.css", html)
            self.assertIn('href="#main-content"', html)
            self.assertIn('id="main-content"', html)
            self.assertIn('rel="canonical"', html)
            self.assertIn("prefers-color-scheme: dark", html)
            self.assertNotIn("floating-channels-dock", html)

    def test_js_bundle_under_15kb_budget(self):
        js_path = Path(settings.BASE_DIR) / "static" / "js" / "main.js"
        self.assertLess(js_path.stat().st_size, 15 * 1024)


class R2ModelsAndDataMigrationsRegressionTests(TestCase):
    """Redesign Step 2: §6 model fields, CV PDF validator, /cv/ redirect, and reversible data migrations."""

    def test_site_setting_fields_and_cv_pdf_validation_and_redirect(self):
        from django.core.exceptions import ValidationError
        from django.core.files.uploadedfile import SimpleUploadedFile
        from apps.site_settings.models import SiteSetting

        field_names = {f.name for f in SiteSetting._meta.get_fields()}
        for expected in (
            "job_title", "subtitle", "summary", "availability", "location",
            "cv_file", "github_url", "linkedin_url", "scholar_url", "orcid_url", "og_image",
        ):
            self.assertIn(expected, field_names)
        self.assertNotIn("social_links", field_names)

        # /cv/ renders the printable HTML CV page; /cv/download/ redirects to /cv/ when no PDF is uploaded
        http = Client()
        self.assertEqual(http.get(reverse("cv")).status_code, 200)
        res_empty = http.get(reverse("cv_download"))
        self.assertRedirects(res_empty, reverse("cv"))

        # Reject fake PDF on full_clean()
        bad_setting = SiteSetting(
            site_title="Site",
            cv_file=SimpleUploadedFile("cv.pdf", b"not a real pdf", content_type="application/pdf"),
        )
        with self.assertRaises(ValidationError):
            bad_setting.full_clean()

        # Accept genuine PDF on singleton SiteSetting and /cv/download/ redirects to its URL
        valid_pdf = SimpleUploadedFile(
            "hijbullah_cv.pdf",
            b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF\n",
            content_type="application/pdf",
        )
        setting = SiteSetting.objects.first() or SiteSetting(site_title="Site")
        setting.cv_file = valid_pdf
        setting.full_clean()
        setting.save()
        res_cv = http.get(reverse("cv_download"))
        self.assertEqual(res_cv.status_code, 302)
        self.assertEqual(res_cv.url, setting.cv_file.url)

    def test_project_research_ailab_experience_contact_new_fields(self):
        import datetime
        from apps.experience.models import Experience

        proj = Project.objects.create(
            title="PyLibrary",
            role="Lead Developer",
            year=2025,
            outcome="Used daily by the IUBAT library.",
            is_live=True,
            status="live",
        )
        self.assertEqual(proj.get_status_display(), "Live")
        self.assertTrue(proj.is_live)

        self.assertEqual(AILab._meta.verbose_name, "Experiment")
        exp_ai = AILab.objects.create(title="YOLOv11", dataset_url="example.com/dataset")
        self.assertEqual(exp_ai.dataset_url, "https://example.com/dataset")

        exp = Experience.objects.create(
            role="Research Assistant",
            organization="IUBAT",
            location="Dhaka",
            employment_type="research",
            start_date=datetime.date(2025, 1, 1),
        )
        self.assertEqual(exp.display_period, "Jan 2025 – Present")

        c = Contact.objects.create(
            name="Prof",
            email="prof@uni.edu",
            inquiry_type="research",
            subject="Paper collab",
            message="Interested",
            budget="",
            timeline="Q2 2026",
        )
        self.assertEqual(c.get_inquiry_type_display(), "Research collaboration")

    def test_data_migrations_preserve_contributors_and_legacy_inquiries(self):
        from importlib import import_module
        from django.apps import apps

        r_mig = import_module("apps.research.migrations.0007_migrate_contributors_to_authors")
        p_mig = import_module("apps.projects.migrations.0007_migrate_project_status_and_is_live")
        c_mig = import_module("apps.contact.migrations.0012_migrate_legacy_inquiries_to_contact")

        paper = Research.objects.create(
            title="QuickTap",
            contributors="H. Rahman, S. A. H. Pranto, M. T. B. O. Hijbullah",
            authors="",
        )
        r_mig.migrate_contributors_to_authors(apps, None)
        paper.refresh_from_db()
        self.assertEqual(paper.authors_list, ["H. Rahman", "S. A. H. Pranto", "M. T. B. O. Hijbullah"])

        proj = Project.objects.create(title="Live App", live_link="https://example.com", is_live=False, status="ongoing")
        p_mig.migrate_project_status_and_is_live(apps, None)
        proj.refresh_from_db()
        self.assertTrue(proj.is_live)

        HireRequest.objects.create(
            name="Client A",
            email="clienta@example.com",
            work_details="Build Django portal",
            proposed_rate=30000,
            currency="BDT",
            rate_type="task",
            duration="1 month",
        )
        ProjectAcquisition.objects.create(project=proj, email="buyer@example.com", phone="01700000000", message="License?")
        ResearchContribution.objects.create(research=paper, email="collab@uni.edu", message="Can we extend dataset?")

        c_mig.migrate_legacy_inquiries_to_contact(apps, None)
        # Running twice must remain idempotent
        c_mig.migrate_legacy_inquiries_to_contact(apps, None)

        self.assertEqual(Contact.objects.filter(email="clienta@example.com", inquiry_type="freelance").count(), 1)
        self.assertEqual(Contact.objects.filter(email="buyer@example.com", inquiry_type="freelance").count(), 1)
        self.assertEqual(Contact.objects.filter(email="collab@uni.edu", inquiry_type="research").count(), 1)
        # Legacy tables remain intact until Step 6
        self.assertEqual(HireRequest.objects.count(), 1)
        self.assertEqual(ProjectAcquisition.objects.count(), 1)
        self.assertEqual(ResearchContribution.objects.count(), 1)


class R2bCustomizationLayerRegressionTests(TestCase):
    """Redesign Step 2b: §6A defaults, seed command, site_text fallback, WCAG accent checks, caching & signals."""

    def tearDown(self):
        cache.clear()

    def test_seeded_defaults_exist_and_seed_command_never_overwrites_admin_edits(self):
        from django.core.management import call_command
        from apps.core.defaults import HOME_SECTION_DEFAULTS, NAV_ITEM_DEFAULTS, PAGE_CONTENT_DEFAULTS
        from apps.core.models import EmailTemplate, Highlight, HomeSection, InquiryType, NavItem, PageContent, SiteText

        self.assertEqual(PageContent.objects.count(), len(PAGE_CONTENT_DEFAULTS))
        self.assertEqual(HomeSection.objects.count(), len(HOME_SECTION_DEFAULTS))
        self.assertEqual(NavItem.objects.count(), len(NAV_ITEM_DEFAULTS))
        self.assertEqual(InquiryType.objects.count(), 4)
        self.assertEqual(EmailTemplate.objects.count(), 4)
        self.assertGreaterEqual(Highlight.objects.count(), 4)
        self.assertGreater(SiteText.objects.count(), 10)

        # Edit a seeded row and re-run seed_site_content: admin edit must survive
        st = SiteText.objects.get(key="home.hero.primary_cta")
        st.value = "Browse engineering work"
        st.save()

        call_command("seed_site_content", verbosity=0)
        st.refresh_from_db()
        self.assertEqual(st.value, "Browse engineering work")

    def test_site_text_template_tag_reads_db_falls_back_to_defaults_and_resets(self):
        from django.template import Context, Template
        from apps.core.defaults import SITE_TEXT_DEFAULTS
        from apps.core.models import SiteText
        from apps.core.site_content import reset_group_to_defaults

        tpl = Template('{% load site_content %}{% site_text "contact.form.submit" %}')

        # Custom DB edit appears immediately via post_save invalidation
        st = SiteText.objects.get(key="contact.form.submit")
        st.value = "Dispatch inquiry"
        st.save()
        self.assertEqual(tpl.render(Context({})), "Dispatch inquiry")

        # Blank or deleted row falls back to defaults.py (never empty)
        st.delete()
        self.assertEqual(tpl.render(Context({})), SITE_TEXT_DEFAULTS["contact.form.submit"])

        # Reset restores seeded DB row
        reset_group_to_defaults("site_texts")
        self.assertEqual(
            SiteText.objects.get(key="contact.form.submit").value,
            SITE_TEXT_DEFAULTS["contact.form.submit"],
        )

    def test_accent_presets_pass_wcag_aa_and_custom_hex_validator_blocks_low_contrast(self):
        from django.core.exceptions import ValidationError
        from apps.core.colors import DARK_BACKGROUNDS, LIGHT_BACKGROUNDS, contrast_ratio, validate_accent_hex
        from apps.core.defaults import ACCENT_PRESETS

        for name, tokens in ACCENT_PRESETS.items():
            for bg in LIGHT_BACKGROUNDS:
                self.assertGreaterEqual(contrast_ratio(tokens["light"], bg), 4.5, f"{name} light on {bg}")
            self.assertGreaterEqual(contrast_ratio(tokens["light_fg"], tokens["light"]), 4.5, f"{name} light_fg")
            for bg in DARK_BACKGROUNDS:
                self.assertGreaterEqual(contrast_ratio(tokens["dark"], bg), 4.5, f"{name} dark on {bg}")
            self.assertGreaterEqual(contrast_ratio(tokens["dark_fg"], tokens["dark"]), 4.5, f"{name} dark_fg")

        # Low-contrast or invalid hex must raise ValidationError
        for bad_hex in ("#FFFF00", "#111111", "#888888", "not-a-color"):
            with self.assertRaises(ValidationError):
                validate_accent_hex(bad_hex)

    def test_hero_cannot_be_hidden_and_email_template_renders_safely(self):
        from django.core.exceptions import ValidationError
        from apps.core.models import EmailTemplate, HomeSection

        hero_sec = HomeSection.objects.get(key="hero")
        hero_sec.is_visible = False
        with self.assertRaises(ValidationError):
            hero_sec.clean()

        tpl = EmailTemplate.objects.get(key="contact_general")
        subj, body = tpl.render_safe({
            "name": "Ada",
            "owner_name": "Md. Taher Bin Omar Hijbullah",
            "job_title": "Software Developer · Python & Django",
            "site_url": "https://hijbullah.me",
            "message": "MUST NOT ECHO",
        })
        self.assertIn("Md. Taher Bin Omar Hijbullah", subj)
        self.assertIn("Hello Ada", body)
        self.assertNotIn("MUST NOT ECHO", body)

    def test_dashboard_edits_invalidate_cache_and_update_live_html_immediately(self):
        from apps.core.models import NavItem
        from apps.site_settings.models import SiteSetting

        http = Client()
        # Prime cache
        r1 = http.get(reverse("home"))
        self.assertContains(r1, "Projects")

        # Edit nav label + accent preset -> must appear on very next request
        nav = NavItem.objects.get(key="projects")
        nav.label = "Engineering"
        nav.save()

        setting = SiteSetting.objects.first()
        setting.accent_preset = "blue"
        setting.save()

        r2 = http.get(reverse("home"))
        self.assertContains(r2, "Engineering")
        self.assertContains(r2, 'id="site-accent-override"')
        self.assertContains(r2, "#1D4ED8")


class R3HomePageRedesignRegressionTests(TestCase):
    """Redesign Step 3 (§5.1): Dynamic home sections, empty-section hiding, computed highlights, no gimmicks."""

    def tearDown(self):
        cache.clear()

    def test_empty_list_sections_auto_hide_on_fresh_database(self):
        res = Client().get(reverse("home"))
        self.assertEqual(res.status_code, 200)
        html = res.content.decode("utf-8")

        # Hero and Contact CTA render; empty Projects/Research/Skills/Timeline/Testimonials auto-hide
        self.assertIn("Md. Taher Bin Omar Hijbullah", html)
        self.assertIn("Interested in working together?", html)
        self.assertNotIn("Selected projects", html)
        self.assertNotIn("Technical skills", html)
        self.assertNotIn("Experience &amp; education", html)
        self.assertNotIn("Testimonials", html)
        # No gimmicks, no emojis, no public write-feedback button
        self.assertNotIn("animate-pulse", html)
        self.assertNotIn("typing-text", html)
        self.assertNotIn("Write feedback", html)
        self.assertNotIn("💼", html)
        self.assertNotIn("🎓", html)

    def test_populated_home_renders_computed_highlights_bold_author_and_honors_section_order(self):
        import datetime
        from apps.about.models import About
        from apps.core.models import HomeSection
        from apps.experience.models import Experience
        from apps.skills.models import Skill

        About.objects.create(
            long_bio="Building Django production systems at IUBAT.",
            mission_statement="Shipping web apps\nConducting CV research",
            vision_2030="",
        )
        Project.objects.create(
            title="PyLibrary",
            featured=True,
            is_live=True,
            live_link="https://library.example.com",
            status="live",
        )
        Research.objects.create(
            title="QuickTap Paper",
            authors="H. Rahman\nM. T. B. O. Hijbullah",
            venue="IEEE PECCII",
            year=2026,
            publication_type="conference",
            status="published",
        )
        Skill.objects.create(name="Python", category="Languages", level=95)
        Experience.objects.create(
            role="Software Developer",
            organization="IUBAT",
            start_date=datetime.date(2025, 1, 1),
        )
        Feedback.objects.create(name="Hidden Reviewer", comment="Should stay hidden", is_visible=False)
        Feedback.objects.create(name="Approved Reviewer", comment="Solid engineering delivery.", is_visible=True)

        # Verify section heading edit & reordering work dynamically
        proj_sec = HomeSection.objects.get(key="projects")
        proj_sec.heading = "Shipped systems"
        proj_sec.display_order = 2
        proj_sec.save()

        about_sec = HomeSection.objects.get(key="about")
        about_sec.is_visible = True
        about_sec.display_order = 3
        about_sec.save()

        res = Client().get(reverse("home"))
        self.assertEqual(res.status_code, 200)
        html = res.content.decode("utf-8")

        self.assertIn("Shipped systems", html)
        self.assertIn("PyLibrary", html)
        self.assertIn('<strong class="font-semibold text-text">M. T. B. O. Hijbullah</strong>', html)
        self.assertIn("Peer-reviewed publications", html)
        self.assertIn("Systems running live", html)
        self.assertIn("Approved Reviewer", html)
        self.assertNotIn("Hidden Reviewer", html)
        # Reordered: projects appears before about
        self.assertLess(html.index("Shipped systems"), html.index('id="about"'))


class R4ProjectsListAndDetailRegressionTests(TestCase):
    """Redesign Step 4 (§5.2): Uniform projects list without modals, /projects/<slug>/ case study, and JSON-LD."""

    def test_projects_list_renders_empty_state_and_populated_uniform_grid_without_modals(self):
        http = Client()
        empty_res = http.get(reverse("projects"))
        self.assertEqual(empty_res.status_code, 200)
        self.assertContains(empty_res, "No projects published yet.")
        self.assertNotContains(empty_res, "modal-backdrop")
        self.assertNotContains(empty_res, "submit_acquisition")

        from apps.projects.models import Tag

        django_tag = Tag.objects.create(name="Django")
        p = Project.objects.create(
            title="PyLibrary",
            short_description="University library management portal.",
            status="live",
            year=2025,
            featured=True,
            live_link="https://library.example.com",
            github_link="https://github.com/hijbullahx/PyLibrary",
        )
        p.tech_stack.add(django_tag)

        res = http.get(reverse("projects"))
        self.assertEqual(res.status_code, 200)
        html = res.content.decode("utf-8")
        self.assertIn("(1)", html)
        self.assertIn("PyLibrary", html)
        self.assertIn(reverse("project_detail", args=[p.slug]), html)
        self.assertNotIn("col-span-2", html)
        self.assertNotIn("modal-backdrop", html)
        self.assertNotIn("Acquire", html)

    def test_project_detail_renders_case_study_blocks_next_project_and_json_ld(self):
        import json as _json
        import re

        p1 = Project.objects.create(
            title="IntelliGrade",
            short_description="Automated exam grading platform.",
            role="Backend Engineer",
            year=2026,
            problem_statement="Manual grading was slow and error-prone.",
            full_description="Built a Django + MySQL grading workflow.",
            architecture_overview="Django 5 backend\nMySQL database\nWhiteNoise static assets",
            outcome="Used across university courses.",
            github_link="https://github.com/hijbullahx/intelligrade",
            live_link="https://intelligrade.example.com",
            status="live",
            display_order=1,
        )
        p2 = Project.objects.create(
            title="PyLibrary",
            short_description="Library portal.",
            status="completed",
            display_order=2,
        )

        http = Client()
        res = http.get(reverse("project_detail", args=[p1.slug]))
        self.assertEqual(res.status_code, 200)
        html = res.content.decode("utf-8")

        self.assertIn("IntelliGrade", html)
        self.assertIn("Backend Engineer", html)
        self.assertIn("2026", html)
        self.assertIn("Manual grading was slow and error-prone.", html)
        self.assertIn("Built a Django + MySQL grading workflow.", html)
        self.assertIn("Django 5 backend", html)
        self.assertIn("Used across university courses.", html)
        self.assertIn(reverse("project_detail", args=[p2.slug]), html)

        # Verify valid JSON-LD block
        ld_match = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
        self.assertIsNotNone(ld_match)
        ld_data = _json.loads(ld_match.group(1))
        self.assertEqual(ld_data["@type"], "SoftwareSourceCode")
        self.assertEqual(ld_data["name"], "IntelliGrade")
        self.assertEqual(ld_data["codeRepository"], "https://github.com/hijbullahx/intelligrade")

        # Empty blocks are hidden on p2
        res2 = http.get(reverse("project_detail", args=[p2.slug]))
        self.assertEqual(res2.status_code, 200)
        self.assertNotContains(res2, "Outcome &amp; impact")
        self.assertNotContains(res2, "Architecture")

        # Unknown slug returns 404
        self.assertEqual(http.get(reverse("project_detail", args=["does-not-exist"])).status_code, 404)


class R5ResearchAndExperimentsMergeRegressionTests(TestCase):
    """Redesign Step 5 (§5.3): Research citations, bold author, #experiments table, 301 /ai-ml/, ScholarlyArticle JSON-LD."""

    def test_ai_ml_permanently_redirects_to_research_experiments(self):
        res = Client().get("/ai-ml/")
        self.assertEqual(res.status_code, 301)
        self.assertEqual(res["Location"], "/research/#experiments")

    def test_research_page_renders_citations_ongoing_experiments_table_and_json_ld_without_modals(self):
        import json as _json
        import re

        Research.objects.create(
            title="QuickTap: Anti-Proxy Attendance",
            authors="H. Rahman\nS. A. H. Pranto\nM. T. B. O. Hijbullah",
            venue="IEEE PECCII",
            year=2026,
            doi="10.1109/PECCII70991.2026.11662010",
            publication_type="conference",
            status="published",
            abstract="IoT attendance system abstract.",
        )
        Research.objects.create(
            title="Attention-Guided YOLOv11 for Bangladeshi Traffic",
            authors="M. T. B. O. Hijbullah\nCoauthor",
            venue="ICEFronT",
            year=2026,
            publication_type="presented",
            status="active",
        )
        AILab.objects.create(
            title="YOLOv11-CBAM",
            model_name="YOLOv11 + CBAM",
            dataset_name="BD-Traffic",
            dataset_url="https://example.com/bd-traffic",
            accuracy=93.34,
            f1_score=91.2,
            link="https://github.com/hijbullahx/yolo-traffic",
        )

        res = Client().get(reverse("research"))
        self.assertEqual(res.status_code, 200)
        html = res.content.decode("utf-8")

        self.assertIn("QuickTap: Anti-Proxy Attendance", html)
        self.assertIn('<strong class="font-semibold text-text">M. T. B. O. Hijbullah</strong>', html)
        self.assertIn("https://doi.org/10.1109/PECCII70991.2026.11662010", html)
        self.assertIn("<details", html)
        self.assertIn("ICEFronT 2026 • Presented • Active", html)
        self.assertIn('id="experiments"', html)
        self.assertIn("YOLOv11-CBAM", html)
        self.assertIn("BD-Traffic", html)
        self.assertIn("Acc 93.3%", html)
        self.assertIn("F1 91.2%", html)
        # Modals removed
        self.assertNotIn("modal-backdrop", html)
        self.assertNotIn("submit_research_contribution", html)
        self.assertNotIn("submit_ai_lab_collaboration", html)

        ld_match = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
        self.assertIsNotNone(ld_match)
        ld_data = _json.loads(ld_match.group(1))
        self.assertEqual(len(ld_data["@graph"]), 2)
        self.assertEqual(ld_data["@graph"][0]["@type"], "ScholarlyArticle")


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class R6ContactUnifiedFormRegressionTests(TestCase):
    """Redesign Step 6 (§5.4): Single contact form with InquiryType, optional budget/timeline, EmailTemplate auto-reply, inline success."""

    def setUp(self):
        cache.clear()
        self.http = Client()

    def tearDown(self):
        cache.clear()

    def test_contact_page_has_unified_form_no_hire_drawer_and_renders_inline_success(self):
        res = self.http.get(reverse("contact"))
        self.assertEqual(res.status_code, 200)
        html = res.content.decode("utf-8")
        self.assertIn('name="inquiry_type"', html)
        self.assertIn('id="budget-timeline-fields"', html)
        self.assertNotIn("hire-drawer", html)
        self.assertNotIn("submit_hire_request", html)

        mail.outbox.clear()
        post_res = self.http.post(
            reverse("submit_contact"),
            {
                "name": 'Client <script>alert(1)</script>',
                "email": "client@example.com",
                "inquiry_type": "freelance",
                "subject": "Django Web App",
                "message": "Need a production portal <a href='https://evil'>click</a>.",
                "budget": "BDT 50,000",
                "timeline": "3 weeks",
            },
            follow=True,
        )
        self.assertEqual(post_res.status_code, 200)
        self.assertContains(post_res, 'id="contact-inline-success"')

        c = Contact.objects.get(email="client@example.com")
        self.assertEqual(c.inquiry_type, "freelance")
        self.assertEqual(c.budget, "BDT 50,000")
        self.assertEqual(c.timeline, "3 weeks")

        # 2 emails: HTML-escaped auto-reply from EmailTemplate (no visitor message echoed) + admin alert
        self.assertEqual(len(mail.outbox), 2)
        visitor_mail = mail.outbox[0]
        self.assertIn("Project inquiry received", visitor_mail.subject)
        visitor_html = next(body for body, mime in visitor_mail.alternatives if mime == "text/html")
        self.assertNotIn("<script>", visitor_html)
        self.assertNotIn("Need a production portal", visitor_html)
        self.assertNotIn("Need a production portal", visitor_mail.body)
        # Admin alert includes inquiry type, budget, and timeline
        admin_mail = mail.outbox[1]
        self.assertIn("Inquiry Type: freelance", admin_mail.body)
        self.assertIn("Budget: BDT 50,000", admin_mail.body)
        self.assertIn("Timeline: 3 weeks", admin_mail.body)

    def test_non_freelance_inquiry_clears_budget_and_respects_email_toggles(self):
        from apps.site_settings.models import SiteSetting

        setting = SiteSetting.objects.first()
        setting.send_visitor_autoreply = False
        setting.save()

        mail.outbox.clear()
        self.http.post(
            reverse("submit_contact"),
            {
                "name": "Prof",
                "email": "prof@uni.edu",
                "inquiry_type": "research",
                "subject": "Joint Paper",
                "message": "Let us collaborate.",
                "budget": "Should be ignored",
                "timeline": "Should be ignored",
            },
        )
        c = Contact.objects.get(email="prof@uni.edu")
        self.assertEqual(c.inquiry_type, "research")
        self.assertEqual(c.budget, "")
        self.assertEqual(c.timeline, "")
        # Only admin alert sent when visitor auto-reply is disabled
        self.assertEqual(len(mail.outbox), 1)


class R7DashboardSplitAndCustomizationRegressionTests(TestCase):
    """Redesign Step 7 (§5.5 & §6A): Per-section dashboard pages, self-hosted Sortable, live edits & reset-to-default."""

    def setUp(self):
        cache.clear()
        self.http = Client()
        self.admin = User.objects.create_user(
            username="admin_r7",
            email="admin_r7@example.com",
            password="StrongPassword!123",
            is_staff=True,
        )

    def tearDown(self):
        cache.clear()

    def test_all_14_dashboard_sections_require_staff_and_render_without_cdn(self):
        section_urls = (
            "dashboard",
            "dashboard_messages",
            "dashboard_profile",
            "dashboard_projects",
            "dashboard_research",
            "dashboard_experiments",
            "dashboard_experience",
            "dashboard_skills",
            "dashboard_achievements",
            "dashboard_testimonials",
            "dashboard_channels",
            "dashboard_pages",
            "dashboard_appearance",
            "dashboard_emails",
        )
        # Anonymous blocked on every section
        for name in section_urls:
            res = self.http.get(reverse(name))
            self.assertEqual(res.status_code, 302, f"Anonymous allowed on {name}")
            self.assertIn(reverse("dashboard_login"), res.url)

        # Staff allowed on every section, zero external CDN scripts
        self.http.force_login(self.admin)
        for name in section_urls:
            res = self.http.get(reverse(name))
            self.assertEqual(res.status_code, 200, f"Staff failed on {name}")
            html = res.content.decode("utf-8")
            self.assertNotIn("cdn.jsdelivr.net", html)
            self.assertNotIn("cdn.tailwindcss.com", html)
            self.assertIn("/static/vendor/Sortable.min.js", html)

        self.assertTrue((Path(settings.BASE_DIR) / "static" / "vendor" / "Sortable.min.js").exists())
        self.assertFalse((Path(settings.BASE_DIR) / "templates" / "dashboard" / "dashboard.html").exists())

    def test_dashboard_appearance_pages_emails_edits_apply_live_and_reset_to_default(self):
        from apps.core.defaults import SITE_SETTING_DEFAULTS
        from apps.core.models import EmailTemplate, HomeSection, NavItem, PageContent
        from apps.site_settings.models import SiteSetting

        self.http.force_login(self.admin)

        # 1. Appearance: reject low-contrast custom hex, accept valid preset
        bad_res = self.http.post(
            reverse("dashboard_update_appearance"),
            {
                "brand_text": "Custom Brand",
                "default_theme": "dark",
                "accent_preset": "teal",
                "accent_custom_hex": "#FFFF00",
                "header_cta_label": "CV",
                "header_cta_url": "/cv/",
                "next": reverse("dashboard_appearance"),
            },
            follow=True,
        )
        self.assertTrue(any("WCAG AA" in str(m) for m in bad_res.context["messages"]))

        ok_res = self.http.post(
            reverse("dashboard_update_appearance"),
            {
                "brand_text": "Taher Engineering",
                "default_theme": "system",
                "accent_preset": "indigo",
                "accent_custom_hex": "",
                "header_cta_label": "Resume PDF",
                "header_cta_url": "/cv/",
                "footer_text": "Taher Engineering",
                "privacy_note": "No cookies.",
                "next": reverse("dashboard_appearance"),
            },
        )
        self.assertRedirects(ok_res, reverse("dashboard_appearance"))

        home_live = self.http.get(reverse("home"))
        self.assertContains(home_live, "Taher Engineering")
        self.assertContains(home_live, "Resume PDF")
        self.assertContains(home_live, "#4338CA")

        # 2. Reset appearance back to defaults
        self.http.post(reverse("dashboard_reset_defaults", args=["appearance"]))
        self.assertEqual(SiteSetting.objects.first().accent_preset, SITE_SETTING_DEFAULTS["accent_preset"])
        self.assertEqual(SiteSetting.objects.first().brand_text, SITE_SETTING_DEFAULTS["brand_text"])

        # 3. Edit PageContent & HomeSection & EmailTemplate
        pg = PageContent.objects.get(key="projects")
        self.http.post(
            reverse("dashboard_edit_page_content", args=[pg.id]),
            {"title": "Engineering Projects", "meta_description": "Desc", "heading": "Shipped Systems", "intro": "Live apps."},
        )
        self.assertContains(self.http.get(reverse("projects")), "Shipped Systems")

        sec = HomeSection.objects.get(key="contact_cta")
        self.http.post(
            reverse("dashboard_edit_home_section", args=[sec.id]),
            {"eyebrow": "Hire", "heading": "Let us build", "intro": "Reach out.", "cta_label": "Email me", "cta_url": "/contact/", "is_visible": "on", "item_limit": "1"},
        )
        self.assertContains(self.http.get(reverse("home")), "Let us build")

        tpl = EmailTemplate.objects.get(key="contact_general")
        self.http.post(
            reverse("dashboard_edit_email_template", args=[tpl.id]),
            {"subject": "Custom Subject — {owner_name}", "body_text": "Hi {name}!", "is_enabled": "on"},
        )
        tpl.refresh_from_db()
        self.assertEqual(tpl.subject, "Custom Subject — {owner_name}")

        # 4. Section form with `next` redirects back to its own section page
        proj_res = self.http.post(
            reverse("dashboard_add_project"),
            {
                "title": "Dashboard Redirect Test",
                "short_description": "Testing per-section redirect.",
                "status": "completed",
                "next": reverse("dashboard_projects"),
            },
        )
        self.assertRedirects(proj_res, reverse("dashboard_projects"))

        # 5. Reorder API supports home_sections and nav_items
        import json as _json

        sec_ids = list(HomeSection.objects.order_by("display_order").values_list("id", flat=True))
        reversed_ids = list(reversed(sec_ids))
        reorder_res = self.http.post(
            reverse("dashboard_reorder", args=["home_sections"]),
            data=_json.dumps({"order": reversed_ids}),
            content_type="application/json",
        )
        self.assertEqual(reorder_res.status_code, 200)
        self.assertEqual(HomeSection.objects.get(id=reversed_ids[0]).display_order, 0)


class R8SeoSharingAccessibilityAndStaticManifestRegressionTests(TestCase):
    """Redesign Step 8 (§8, §6A.4) & P2-10: sitemap, robots, Person JSON-LD, OG defaults, a11y, manifest storage."""

    def setUp(self):
        cache.clear()
        self.http = Client()

    def tearDown(self):
        cache.clear()

    def test_sitemap_xml_and_robots_txt(self):
        proj = Project.objects.create(
            title="IntelliGrade",
            short_description="Automated grading platform.",
            status="live",
        )

        robots_res = self.http.get("/robots.txt")
        self.assertEqual(robots_res.status_code, 200)
        self.assertIn("text/plain", robots_res["Content-Type"])
        robots_txt = robots_res.content.decode("utf-8")
        self.assertIn("Disallow: /dashboard/", robots_txt)
        self.assertIn("Disallow: /django-admin/", robots_txt)
        self.assertIn("Sitemap:", robots_txt)
        self.assertIn("/sitemap.xml", robots_txt)

        sm_res = self.http.get("/sitemap.xml")
        self.assertEqual(sm_res.status_code, 200)
        sm_xml = sm_res.content.decode("utf-8")
        self.assertIn("<urlset", sm_xml)
        for path in ("/", "/projects/", "/research/", "/contact/", reverse("project_detail", args=[proj.slug])):
            self.assertIn(f"{path}</loc>", sm_xml)

    def test_home_renders_person_json_ld_with_alumni_and_same_as(self):
        import json as _json
        import re
        from apps.education.models import Education
        from apps.site_settings.models import SiteSetting

        setting = SiteSetting.objects.first()
        setting.github_url = "https://github.com/hijbullahx"
        setting.linkedin_url = "https://linkedin.com/in/hijbullah"
        setting.scholar_url = "https://scholar.google.com/citations?user=demo"
        setting.save()

        Education.objects.create(
            degree_name="B.Sc. in CSE",
            institution_name="IUBAT — International University of Business Agriculture and Technology",
            is_current=True,
            is_active=True,
        )

        res = self.http.get(reverse("home"))
        self.assertEqual(res.status_code, 200)
        html = res.content.decode("utf-8")

        ld_match = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
        self.assertIsNotNone(ld_match)
        data = _json.loads(ld_match.group(1))
        self.assertEqual(data["@type"], "Person")
        self.assertIn("Hijbullah", data["name"])
        self.assertIn("Software Developer", data["jobTitle"])
        self.assertIn("IUBAT", data["alumniOf"]["name"])
        self.assertIn("https://github.com/hijbullahx", data["sameAs"])
        self.assertIn("https://linkedin.com/in/hijbullah", data["sameAs"])
        self.assertIn("https://scholar.google.com/citations?user=demo", data["sameAs"])

    def test_public_pages_seo_og_default_heading_hierarchy_and_section_6a4(self):
        import gzip
        import re
        from PIL import Image
        from apps.core.models import PageContent

        proj = Project.objects.create(
            title="PyLibrary",
            short_description="University library portal.",
            status="live",
        )

        # Verify default OG image exists at 1200x630
        og_path = Path(settings.BASE_DIR) / "static" / "images" / "og-default.png"
        self.assertTrue(og_path.exists())
        with Image.open(og_path) as im:
            self.assertEqual(im.size, (1200, 630))

        # Check all public pages for SEO, OG fallback, skip link, 1 <h1>, and non-skipping headings
        pages = [
            (reverse("home"), None),
            (reverse("projects"), PageContent.objects.get(key="projects").heading),
            (reverse("project_detail", args=[proj.slug]), "PyLibrary"),
            (reverse("research"), PageContent.objects.get(key="research").heading),
            (reverse("contact"), PageContent.objects.get(key="contact").heading),
        ]
        for url, expected_heading in pages:
            res = self.http.get(url)
            self.assertEqual(res.status_code, 200, f"Failed GET {url}")
            html = res.content.decode("utf-8")

            self.assertIn('rel="canonical"', html)
            self.assertIn('property="og:title"', html)
            self.assertIn('property="og:description"', html)
            self.assertIn('property="og:image"', html)
            self.assertIn('name="twitter:image"', html)
            self.assertIn("og-default", html)
            self.assertIn('href="#main-content"', html)
            self.assertNotIn("cdn.tailwindcss.com", html)
            self.assertNotIn("fonts.googleapis.com", html)

            if expected_heading:
                from django.utils.html import escape as _escape
                self.assertIn(_escape(expected_heading), html)

            # Exactly one <h1> per page and never skipping heading levels (e.g. h1 -> h3)
            headings = [int(h) for h in re.findall(r"<h([1-6])\b", html, re.I)]
            self.assertEqual(headings.count(1), 1, f"Expected exactly 1 <h1> on {url}, got {headings}")
            for prev, curr in zip(headings, headings[1:]):
                self.assertLessEqual(curr - prev, 1, f"Skipped heading level h{prev}->h{curr} on {url}")

        # P2-10: CompressedManifestStaticFilesStorage configured for production (non-test runs)
        settings_src = (Path(settings.BASE_DIR) / "config" / "settings.py").read_text(encoding="utf-8")
        self.assertIn("whitenoise.storage.CompressedManifestStaticFilesStorage", settings_src)

        # Performance budgets & clean JS (no innerHTML in main.js)
        css_bytes = (Path(settings.BASE_DIR) / "static" / "css" / "site.css").read_bytes()
        js_path = Path(settings.BASE_DIR) / "static" / "js" / "main.js"
        js_text = js_path.read_text(encoding="utf-8")
        self.assertLess(len(gzip.compress(css_bytes)), 30 * 1024)
        self.assertLess(len(js_text.encode("utf-8")), 15 * 1024)
        self.assertNotIn("innerHTML", js_text)
        self.assertIn("closeMobileMenu(true)", js_text)


class P3AnalyticsPrivacyAndAccuracyRegressionTests(TestCase):
    """Phase 3 & P2-4: Spoof-proof IP extraction, is_private, daily-salted IP hash, bot filter, 30-min dedup, no ip-api.com."""

    def setUp(self):
        cache.clear()
        self.api = APIClient()

    def tearDown(self):
        cache.clear()

    def test_safe_ip_extraction_ignores_spoofed_left_xff_and_prefers_cf_connecting_ip(self):
        from django.test import RequestFactory
        from apps.core.views import get_client_ip, is_private_ip

        rf = RequestFactory()

        # Left-most XFF is spoofed by visitor; right-most is added by reverse proxy
        req_xff = rf.post(
            "/api/analytics/visit/",
            HTTP_X_FORWARDED_FOR="8.8.8.8, 203.0.113.42",
            REMOTE_ADDR="127.0.0.1",
        )
        self.assertEqual(get_client_ip(req_xff), "203.0.113.42")

        # CF-Connecting-IP wins when present
        req_cf = rf.post(
            "/api/analytics/visit/",
            HTTP_CF_CONNECTING_IP="198.51.100.7",
            HTTP_X_FORWARDED_FOR="8.8.8.8, 203.0.113.42",
            REMOTE_ADDR="127.0.0.1",
        )
        self.assertEqual(get_client_ip(req_cf), "198.51.100.7")

        # Full RFC1918 private check including 172.20.x.x (previously missed)
        for priv in ("127.0.0.1", "::1", "10.0.0.5", "172.16.0.1", "172.20.4.9", "192.168.1.25"):
            self.assertTrue(is_private_ip(priv), f"Expected {priv} to be private")
        self.assertFalse(is_private_ip("93.184.216.34"))

    def test_record_visit_hashes_ip_filters_bots_deduplicates_30m_and_uses_cf_country(self):
        import datetime as _dt
        from apps.core.models import PageVisit
        from apps.core.views import hash_visitor_ip

        raw_ip = "93.184.216.34"

        # 1. Bots are ignored completely
        for bot_ua in (
            "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
            "SomeWebCrawler/1.0",
            "Baiduspider/2.0",
            "Slackbot-LinkExpanding 1.0 (+https://api.slack.com/robots) preview",
        ):
            res = self.api.post(
                "/api/analytics/visit/",
                {"page": "home"},
                format="json",
                HTTP_USER_AGENT=bot_ua,
                HTTP_CF_CONNECTING_IP=raw_ip,
            )
            self.assertEqual(res.status_code, 200)
        self.assertEqual(PageVisit.objects.count(), 0)

        # 2. Normal visitor recorded with daily-salted 16-char hash (never raw IP) + CF-IPCountry
        human_ua = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/130.0 Safari/537.36"
        res1 = self.api.post(
            "/api/analytics/visit/",
            {"page": "home"},
            format="json",
            HTTP_USER_AGENT=human_ua,
            HTTP_CF_CONNECTING_IP=raw_ip,
            HTTP_CF_IPCOUNTRY="BD",
        )
        self.assertEqual(res1.status_code, 200)
        self.assertEqual(PageVisit.objects.count(), 1)

        visit = PageVisit.objects.first()
        self.assertNotEqual(visit.ip_address, raw_ip)
        self.assertEqual(len(visit.ip_address), 16)
        self.assertEqual(visit.ip_address, hash_visitor_ip(raw_ip))
        self.assertEqual(visit.country, "BD")

        # Daily salt rotates across dates
        h_day1 = hash_visitor_ip(raw_ip, for_date=_dt.date(2026, 12, 29))
        h_day2 = hash_visitor_ip(raw_ip, for_date=_dt.date(2026, 12, 30))
        self.assertNotEqual(h_day1, h_day2)

        # 3. Reloading same page within 30 minutes is deduplicated
        self.api.post(
            "/api/analytics/visit/",
            {"page": "home"},
            format="json",
            HTTP_USER_AGENT=human_ua,
            HTTP_CF_CONNECTING_IP=raw_ip,
        )
        self.assertEqual(PageVisit.objects.count(), 1)

        # 4. Navigating to a different page records a new page view
        self.api.post(
            "/api/analytics/visit/",
            {"page": "projects"},
            format="json",
            HTTP_USER_AGENT=human_ua,
            HTTP_CF_CONNECTING_IP=raw_ip,
        )
        self.assertEqual(PageVisit.objects.count(), 2)

        # 5. Blocking ip-api.com call is gone (P2-4) & plain wording in dashboard
        views_src = (Path(settings.BASE_DIR) / "apps" / "core" / "views.py").read_text(encoding="utf-8")
        self.assertNotIn("ip-api.com", views_src)
        dash_src = (Path(settings.BASE_DIR) / "apps" / "core" / "dashboard_views.py").read_text(encoding="utf-8")
        self.assertNotIn("telemetry", dash_src.lower())
        self.assertNotIn("total_clicks", dash_src)


class P4CleanupAndRepoHygieneRegressionTests(TestCase):
    """Phase 4: Dead code/stale deploy cleanup, sanitized .env.example, thread-safe email_utils, favicon prune, 404/500."""

    def test_dead_files_removed_and_env_example_sanitized(self):
        repo_root = Path(settings.BASE_DIR).parent
        removed_paths = [
            Path(settings.BASE_DIR) / "apps" / "blog",
            Path(settings.BASE_DIR) / "static" / "style.css",
            Path(settings.BASE_DIR) / "static" / "images" / "grid.svg",
            Path(settings.BASE_DIR) / "deploy.sh",
            Path(settings.BASE_DIR) / "passenger_wsgi.py",
            Path(settings.BASE_DIR) / "Procfile",
            Path(settings.BASE_DIR) / "railway.json",
            repo_root / "CNAME",
            repo_root / "DASHBOARD_IMPLEMENTATION.md",
            repo_root / "DEPLOYMENT_HIJBULLAH.ME.md",
            repo_root / "docs" / "architecture.md",
        ]
        for p in removed_paths:
            self.assertFalse(p.exists(), f"Expected dead path {p} to be removed")

        # Root cPanel files and single accurate README remain
        self.assertTrue((repo_root / "deploy.sh").exists())
        self.assertTrue((repo_root / "passenger_wsgi.py").exists())
        self.assertTrue((repo_root / "README.md").exists())

        env_ex = (Path(settings.BASE_DIR) / ".env.example").read_text(encoding="utf-8")
        self.assertNotIn("helpline", env_ex.lower())
        self.assertIn("DEBUG=False", env_ex)
        self.assertIn("EMAIL_IMAP_PORT=", env_ex)
        self.assertIn("EMAIL_LOCAL_HOSTNAME=", env_ex)
        self.assertIn("DB_ENGINE=", env_ex)
        self.assertIn("CSRF_TRUSTED_ORIGINS=", env_ex)

    def test_email_utils_no_per_send_dotenv_and_thread_local_errors(self):
        email_src = (Path(settings.BASE_DIR) / "apps" / "core" / "email_utils.py").read_text(encoding="utf-8")
        self.assertNotIn("load_dotenv", email_src)
        self.assertNotIn("global LAST_EMAIL_ERROR", email_src)
        self.assertIn("threading.local()", email_src)

    def test_custom_404_and_500_templates_exist_and_render(self):
        from django.template.loader import render_to_string

        self.assertTrue((Path(settings.BASE_DIR) / "templates" / "404.html").exists())
        self.assertTrue((Path(settings.BASE_DIR) / "templates" / "500.html").exists())

        res_404 = Client().get("/this-route-definitely-does-not-exist-404/")
        self.assertEqual(res_404.status_code, 404)
        self.assertContains(res_404, "Page not found", status_code=404)

        # Standalone 500.html renders without any DB/context variables
        html_500 = render_to_string("500.html")
        self.assertIn("Something went wrong", html_500)
        self.assertNotIn("{%", html_500)

    def test_round_favicon_view_deletes_stale_cached_pngs(self):
        import io as _io
        import tempfile
        from PIL import Image
        from django.core.files.uploadedfile import SimpleUploadedFile
        from apps.hero.models import Hero

        buf = _io.BytesIO()
        Image.new("RGB", (64, 64), (15, 118, 110)).save(buf, format="PNG")
        img_file = SimpleUploadedFile("avatar.png", buf.getvalue(), content_type="image/png")

        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(MEDIA_ROOT=tmp_media):
                hero = Hero.objects.create(name="Test Owner", is_active=True, profile_image=img_file)
                fav_dir = Path(tmp_media) / "favicons"
                fav_dir.mkdir(parents=True, exist_ok=True)
                stale = fav_dir / f"favicon_{hero.id}_1.png"
                stale.write_bytes(b"stale")

                res = Client().get(reverse("round_favicon"))
                self.assertEqual(res.status_code, 200)
                self.assertEqual(res["Content-Type"], "image/png")
                self.assertFalse(stale.exists(), "Stale favicon PNG should be removed when regenerating")
                generated = list(fav_dir.glob(f"favicon_{hero.id}_*.png"))
                self.assertEqual(len(generated), 1)


class P5SmokeAndCiRegressionTests(TestCase):
    """Phase 5: Smoke tests on empty DB and seeded DB across all public pages + GitHub Actions CI workflow."""

    def setUp(self):
        cache.clear()
        self.http = Client()

    def tearDown(self):
        cache.clear()

    def test_public_pages_return_200_on_completely_empty_database(self):
        from apps.about.models import About
        from apps.achievements.models import Achievement
        from apps.ai_lab.models import AILab
        from apps.contact.models import Contact, ContactProfile, Feedback
        from apps.core.models import EmailTemplate, Highlight, HomeSection, InquiryType, NavItem, PageContent, SiteText
        from apps.education.models import Education
        from apps.experience.models import Experience
        from apps.hero.models import Hero
        from apps.research.models import Research
        from apps.site_settings.models import SiteSetting
        from apps.skills.models import Skill

        for model in (
            SiteSetting,
            Hero,
            About,
            Skill,
            Project,
            Research,
            AILab,
            Experience,
            Education,
            Achievement,
            Feedback,
            Contact,
            ContactProfile,
            SiteText,
            PageContent,
            HomeSection,
            NavItem,
            Highlight,
            InquiryType,
            EmailTemplate,
        ):
            model.objects.all().delete()
        cache.clear()

        for route in ("/", "/projects/", "/research/", "/contact/", "/robots.txt", "/sitemap.xml", "/health/"):
            res = self.http.get(route)
            self.assertEqual(res.status_code, 200, f"Empty DB failed on {route}")

        # Single project detail also returns 200 when only a minimal Project exists
        p = Project.objects.create(title="Minimal Project", short_description="Smoke test.")
        self.assertEqual(self.http.get(reverse("project_detail", args=[p.slug])).status_code, 200)

    def test_public_pages_return_200_with_seeded_content_and_models(self):
        import datetime as _dt
        from django.core.management import call_command
        from apps.about.models import About
        from apps.ai_lab.models import AILab
        from apps.contact.models import ContactProfile, Feedback
        from apps.education.models import Education
        from apps.experience.models import Experience
        from apps.hero.models import Hero
        from apps.projects.models import Tag
        from apps.research.models import Research
        from apps.skills.models import Skill

        call_command("seed_site_content")
        Hero.objects.create(name="Md. Taher Bin Omar Hijbullah", is_active=True)
        About.objects.create(long_bio="Backend engineer and researcher.", mission_statement="Building web systems")
        Skill.objects.create(name="Django", category="Backend")
        tag = Tag.objects.create(name="Python")
        p = Project.objects.create(
            title="Seeded Platform",
            short_description="Production platform.",
            role="Lead Developer",
            year=2026,
            status="live",
            is_live=True,
            live_link="https://example.com",
            github_link="https://github.com/hijbullahx/seeded",
            featured=True,
        )
        p.tech_stack.add(tag)
        Research.objects.create(
            title="Seeded Paper",
            authors="M. T. B. O. Hijbullah\nCoauthor",
            venue="IEEE PECCII",
            year=2026,
            status="published",
            publication_type="conference",
        )
        AILab.objects.create(title="Seeded Benchmark", model_name="YOLOv11", dataset_name="BD-Traffic", accuracy=92.5)
        Experience.objects.create(role="Software Developer", organization="Test Org", start_date=_dt.date(2024, 1, 1))
        Education.objects.create(degree_name="B.Sc. in CSE", institution_name="IUBAT", is_current=True, is_active=True)
        Feedback.objects.create(name="Reviewer", comment="Great work.", is_visible=True)
        ContactProfile.objects.create(title="Email", link="mailto:info@hijbullah.me", icon_type="gmail", is_active=True)
        cache.clear()

        for route in (
            "/",
            "/projects/",
            reverse("project_detail", args=[p.slug]),
            "/research/",
            "/contact/",
            "/robots.txt",
            "/sitemap.xml",
            "/health/",
        ):
            res = self.http.get(route)
            self.assertEqual(res.status_code, 200, f"Seeded DB failed on {route}")

    def test_github_actions_ci_workflow_exists_and_runs_required_checks(self):
        wf_path = Path(settings.BASE_DIR).parent / ".github" / "workflows" / "test.yml"
        self.assertTrue(wf_path.exists(), "CI workflow .github/workflows/test.yml must exist")
        wf_text = wf_path.read_text(encoding="utf-8")
        self.assertIn("manage.py check", wf_text)
        self.assertIn("manage.py makemigrations --check", wf_text)
        self.assertIn("manage.py test", wf_text)

    @override_settings(EMAIL_ASYNC_SEND=True)
    def test_p2_3_dispatch_email_async_uses_on_commit_daemon_thread(self):
        import threading
        from apps.core.email_utils import dispatch_email_async

        done_event = threading.Event()
        caller_thread = threading.current_thread().ident
        worker_info = {}

        def _fake_send(val):
            worker_info["tid"] = threading.current_thread().ident
            worker_info["daemon"] = threading.current_thread().daemon
            worker_info["val"] = val
            done_event.set()

        with self.captureOnCommitCallbacks(execute=True):
            dispatch_email_async(_fake_send, "ok")

        self.assertTrue(done_event.wait(timeout=3.0), "Background email thread did not execute")
        self.assertNotEqual(worker_info["tid"], caller_thread)
        self.assertTrue(worker_info["daemon"])
        self.assertEqual(worker_info["val"], "ok")


class R2_1CriticalFixesAndCleanWordingTests(TestCase):
    """Round 2 Step R2-1 (P6-1, P6-3, P6-4, P7-1): RGB opacity CSS tokens, FileBasedCache, media fallback, clean wording."""

    def test_rgb_tokens_enable_tailwind_opacity_modifiers_in_compiled_css(self):
        from apps.core.colors import resolve_accent_tokens

        css_text = (Path(settings.BASE_DIR) / "static" / "css" / "site.css").read_text(encoding="utf-8")
        self.assertIn("--accent-rgb:", css_text)
        self.assertIn("bg-accent\\/80", css_text)
        self.assertIn("hover\\:bg-bg\\/60", css_text)

        tokens = resolve_accent_tokens()
        self.assertEqual(tokens["light_rgb"], "15 118 110")
        self.assertEqual(tokens["dark_rgb"], "45 212 191")

    def test_multiworker_filebased_cache_media_fallback_and_removed_api_router(self):
        settings_src = (Path(settings.BASE_DIR) / "config" / "settings.py").read_text(encoding="utf-8")
        self.assertIn("django.core.cache.backends.filebased.FileBasedCache", settings_src)
        self.assertIn("SERVE_MEDIA_VIA_DJANGO", settings_src)
        self.assertFalse((Path(settings.BASE_DIR) / "config" / "api_router.py").exists())

    def test_no_robotic_or_scifi_wording_in_dashboard_or_emails(self):
        dash_src = (Path(settings.BASE_DIR) / "apps" / "core" / "dashboard_views.py").read_text(encoding="utf-8").lower()
        email_src = (Path(settings.BASE_DIR) / "apps" / "core" / "email_utils.py").read_text(encoding="utf-8").lower()
        for banned in (
            "control studio active",
            "executive studio",
            "admin clearance",
            "administrative clearance",
            "deployed to showcase",
            "transmission deleted",
        ):
            self.assertNotIn(banned, dash_src, f"Found robotic phrase '{banned}' in dashboard_views.py")
        for banned in (
            "executive response",
            "in reference to transmission",
            "ai/ml enthusiast",
            "hijbullahhub",
        ):
            self.assertNotIn(banned, email_src, f"Found legacy phrase '{banned}' in email_utils.py")


class R2_2EditorialTypographyAndVisualRefinementTests(TestCase):
    """Round 2 Step R2-2 (§10.1): Source Serif 4 self-hosted, short_brand_text, clean CTA hierarchy, no blank card placeholders."""

    def test_source_serif_4_self_hosted_and_editorial_tokens_compiled(self):
        font_path = Path(settings.BASE_DIR) / "static" / "fonts" / "source-serif-4-var-latin.woff2"
        self.assertTrue(font_path.exists())
        self.assertEqual(font_path.read_bytes()[:4], b"wOF2")

        css_text = (Path(settings.BASE_DIR) / "static" / "css" / "site.css").read_text(encoding="utf-8")
        self.assertIn("Source Serif 4", css_text)
        self.assertIn(".font-serif", css_text)
        self.assertIn(".text-display", css_text)
        self.assertIn(".text-section", css_text)

    def test_short_brand_text_single_hero_primary_cta_and_no_blank_project_placeholder(self):
        Project.objects.create(
            title="Typographic Card Project",
            short_description="Project with no cover image.",
            status="completed",
            featured=True,
        )
        res = Client().get(reverse("home"))
        self.assertEqual(res.status_code, 200)
        html = res.content.decode("utf-8")

        # Responsive compact mobile brand + full desktop brand
        self.assertIn('class="sm:hidden">Taher Hijbullah</span>', html)
        self.assertIn("source-serif-4-var-latin.woff2", html)
        self.assertIn("font-serif text-display", html)

        # Project card without image does NOT render an empty aspect-video grey placeholder
        proj_res = Client().get(reverse("projects"))
        self.assertEqual(proj_res.status_code, 200)
        self.assertNotContains(proj_res, "img-placeholder")


class R2_3AcademicAndScholarshipFeaturesTests(TestCase):
    """Round 2 Step R2-3 (§10.2): Printable /cv/, BibTeX copy, Research Interests, Achievements & NewsItem on Home."""

    def setUp(self):
        cache.clear()
        self.http = Client()

    def tearDown(self):
        cache.clear()

    def test_printable_cv_page_bibtex_research_interests_achievements_and_news(self):
        import datetime as _dt
        from apps.achievements.models import Achievement
        from apps.core.models import NewsItem
        from apps.education.models import Education
        from apps.site_settings.models import SiteSetting

        setting = SiteSetting.objects.first()
        setting.research_interests = "Computer Vision\nEdge AI & IoT"
        setting.save()

        Education.objects.create(
            degree_name="B.Sc. in Computer Science & Engineering",
            institution_name="IUBAT",
            result="CGPA 3.90/4.00",
            thesis_title="Attention-Guided YOLOv11 for Bangladeshi Traffic",
            advisor="Dr. Supervisor",
            is_current=True,
            is_active=True,
        )
        paper = Research.objects.create(
            title="QuickTap: Anti-Proxy Attendance",
            authors="H. Rahman\nM. T. B. O. Hijbullah",
            venue="IEEE PECCII",
            year=2026,
            doi="10.1109/PECCII70991.2026.11662010",
            publication_type="conference",
            status="published",
        )
        Achievement.objects.create(
            title="Dean's Honor List",
            issuer="IUBAT",
            date=_dt.date(2025, 12, 1),
        )
        NewsItem.objects.create(
            date=_dt.date(2026, 2, 10),
            text="QuickTap paper published at IEEE PECCII 2026.",
            is_visible=True,
        )

        # BibTeX generator produces valid @inproceedings citation
        bib = paper.bibtex
        self.assertTrue(bib.startswith("@inproceedings{"))
        self.assertIn("QuickTap: Anti-Proxy Attendance", bib)
        self.assertIn("H. Rahman and M. T. B. O. Hijbullah", bib)
        self.assertIn("10.1109/PECCII70991.2026.11662010", bib)

        # /cv/ renders full structured academic CV with print button
        cv_res = self.http.get(reverse("cv"))
        self.assertEqual(cv_res.status_code, 200)
        cv_html = cv_res.content.decode("utf-8")
        self.assertIn("data-print-page", cv_html)
        self.assertIn("Computer Vision", cv_html)
        self.assertIn("Attention-Guided YOLOv11 for Bangladeshi Traffic", cv_html)
        self.assertIn("Dr. Supervisor", cv_html)
        self.assertIn("Dean&#x27;s Honor List", cv_html)
        self.assertIn("QuickTap: Anti-Proxy Attendance", cv_html)

        # /research/ includes BibTeX copy button and research interests
        res_research = self.http.get(reverse("research"))
        self.assertEqual(res_research.status_code, 200)
        self.assertContains(res_research, "BibTeX")
        self.assertContains(res_research, "Computer Vision")

        # Home page renders NewsItem, Research Interests, and Achievements
        res_home = self.http.get(reverse("home"))
        self.assertEqual(res_home.status_code, 200)
        self.assertContains(res_home, "QuickTap paper published at IEEE PECCII 2026.")
        self.assertContains(res_home, "Dean&#x27;s Honor List")
        self.assertContains(res_home, "Edge AI &amp; IoT")

    def test_dashboard_can_manage_news_items(self):
        from apps.core.models import NewsItem

        admin = User.objects.create_user(username="admin_r23", password="StrongPassword!123", is_staff=True)
        self.http.force_login(admin)

        add_res = self.http.post(
            reverse("dashboard_add_news"),
            {"date": "2026-03-01", "text": "Presented traffic paper at ICEFronT.", "is_visible": "on", "next": reverse("dashboard_profile")},
        )
        self.assertRedirects(add_res, reverse("dashboard_profile"))
        item = NewsItem.objects.get(text="Presented traffic paper at ICEFronT.")

        del_res = self.http.post(
            reverse("dashboard_delete_news", args=[item.id]),
            {"next": reverse("dashboard_profile")},
        )
        self.assertRedirects(del_res, reverse("dashboard_profile"))
        self.assertFalse(NewsItem.objects.filter(id=item.id).exists())


class R2_4SecurityHeadersAndDashboardUxTests(TestCase):
    """Round 2 Step R2-4 (P7-3, P7-4): Permissions-Policy & CSP headers, no inline onclick in base.html, message search & read toggle."""

    def test_security_headers_present_and_no_inline_onclick_in_base(self):
        res = Client().get(reverse("home"))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res["Permissions-Policy"], "camera=(), microphone=(), geolocation=()")
        csp = res["Content-Security-Policy"]
        self.assertIn("default-src 'self'", csp)
        self.assertIn("object-src 'none'", csp)
        self.assertIn("frame-ancestors 'none'", csp)

        base_src = (Path(settings.BASE_DIR) / "templates" / "base.html").read_text(encoding="utf-8")
        self.assertNotIn("onclick=", base_src)
        self.assertIn("data-dismiss-parent", base_src)

    def test_dashboard_messages_search_unread_filter_and_toggle_read(self):
        admin = User.objects.create_user(username="admin_r24", password="StrongPassword!123", is_staff=True)
        c1 = Contact.objects.create(name="Prof. Alice", email="alice@uni.edu", subject="PhD Admission", message="Let us talk.", is_read=False)
        c2 = Contact.objects.create(name="Bob Recruiter", email="bob@corp.com", subject="Backend Role", message="Django role.", is_read=True)

        http = Client()
        http.force_login(admin)

        # Unread-only filter shows only c1
        res_unread = http.get(reverse("dashboard_messages") + "?unread=1")
        self.assertContains(res_unread, "Prof. Alice")
        self.assertNotContains(res_unread, "Bob Recruiter")

        # Search query finds c2
        res_search = http.get(reverse("dashboard_messages") + "?q=Django")
        self.assertContains(res_search, "Bob Recruiter")
        self.assertNotContains(res_search, "Prof. Alice")

        # Toggle c1 read -> True
        toggle_res = http.post(
            reverse("dashboard_toggle_contact_read", args=[c1.id]),
            {"next": reverse("dashboard_messages")},
        )
        self.assertRedirects(toggle_res, reverse("dashboard_messages"))
        c1.refresh_from_db()
        self.assertTrue(c1.is_read)

        # Outbound messages are separated into the Sent tab, not mixed into Site Inbox
        Contact.objects.create(name="Out Recip", email="out@example.com", subject="[Outbound] Hello", message="Sent body", is_read=True)
        res_inbox = http.get(reverse("dashboard_messages") + "?tab=inbox")
        self.assertContains(res_inbox, "Prof. Alice")
        self.assertNotContains(res_inbox, "[Outbound] Hello")
        res_sent = http.get(reverse("dashboard_messages") + "?tab=sent")
        self.assertContains(res_sent, "[Outbound] Hello")
        res_imap = http.get(reverse("dashboard_messages") + "?tab=mailbox")
        self.assertContains(res_imap, 'data-autoload="true"')


class R3_1LiveProductionFixesTests(TestCase):
    """Round 3 Step R3-1 (P9-1..P9-7): Unified footer/CV socials, no duplicate contact text, dynamic highlights, clean_summary, smart experiments/timeline."""

    def setUp(self):
        cache.clear()
        self.http = Client()

    def tearDown(self):
        cache.clear()

    def test_footer_and_cv_inherit_contact_profile_github_and_linkedin(self):
        from apps.contact.models import ContactProfile
        from apps.hero.models import Hero

        ContactProfile.objects.create(title="GitHub", link="https://github.com/hijbullahx", icon_type="github", is_active=True)
        ContactProfile.objects.create(title="LinkedIn", link="https://linkedin.com/in/hijbullah", icon_type="linkedin", is_active=True)
        Hero.objects.create(name="MD TAHER BIN OMAR HIJBULLAH", is_active=True)
        cache.clear()

        home_res = self.http.get(reverse("home"))
        self.assertEqual(home_res.status_code, 200)
        html = home_res.content.decode("utf-8")
        # ALL-CAPS Hero.name normalized to SiteSetting title casing
        self.assertNotIn(">MD TAHER BIN OMAR HIJBULLAH<", html)
        self.assertIn("https://github.com/hijbullahx", html)
        self.assertIn("https://linkedin.com/in/hijbullah", html)

        cv_res = self.http.get(reverse("cv"))
        self.assertEqual(cv_res.status_code, 200)
        self.assertContains(cv_res, "https://github.com/hijbullahx")
        self.assertContains(cv_res, "https://linkedin.com/in/hijbullah")

    def test_clean_summary_contact_no_duplicate_smart_timeline_and_experiments(self):
        from apps.education.models import Education

        # P9-4: mid-sentence cut-off short_description cleaned to complete sentence
        p = Project.objects.create(
            title="PyLibrary",
            short_description="PyLibrary is a university library management system developed with Django. The system supports core library workflows including student",
            status="completed",
        )
        self.assertEqual(
            p.clean_summary,
            "PyLibrary is a university library management system developed with Django.",
        )

        # P9-2: /contact/ does not repeat the reply-time sentence twice
        c_res = self.http.get(reverse("contact"))
        c_html = c_res.content.decode("utf-8")
        self.assertEqual(c_html.count("Best way to reach me is email"), 1)
        self.assertIn("Direct channels", c_html)

        # P9-6: Education-only timeline uses "Education" heading instead of "Experience & education"
        Education.objects.create(degree_name="B.Sc. in CSE", institution_name="IUBAT", is_current=True, is_active=True)
        h_res = self.http.get(reverse("home"))
        self.assertContains(h_res, ">Education</h2>")
        self.assertNotContains(h_res, "Experience &amp; education")

        # P9-5: Experiments table hides Dataset column when no datasets are entered and shows details fallback
        AILab.objects.create(title="AeroRUL", model_name="Hybrid Net", details="Remaining useful life prediction on turbofan engines.")
        r_res = self.http.get(reverse("research"))
        self.assertNotContains(r_res, ">Dataset</th>")
        self.assertContains(r_res, "Remaining useful life prediction on turbofan engines.")


class R3_2VisualCraftElevationTests(TestCase):
    """Round 3 Step R3-2 (§11.1): Warm editorial palette, frosted header, elevated cards, left-accent publications, footer nav."""

    def test_warm_editorial_palette_frosted_header_and_footer_nav_compiled(self):
        css_text = (Path(settings.BASE_DIR) / "static" / "css" / "site.css").read_text(encoding="utf-8").lower()
        self.assertIn("#fafaf9", css_text)
        self.assertIn("#0b0d10", css_text)
        self.assertIn("backdrop-blur-md", css_text)

        res = Client().get(reverse("home"))
        self.assertEqual(res.status_code, 200)
        html = res.content.decode("utf-8")
        self.assertIn("bg-bg/85 backdrop-blur-md", html)
        self.assertIn('aria-label="Footer navigation"', html)


class UpdatesAndHonorsTests(TestCase):
    """Verify dedicated /updates/ page, default nav, sitemap, and 100% dashboard CRUD."""

    def setUp(self):
        cache.clear()
        self.http = Client()
        self.admin = User.objects.create_user(
            username="updates_admin",
            password="StrongPassword!123",
            is_staff=True,
        )

    def tearDown(self):
        cache.clear()

    def test_updates_page_renders_visible_news_and_honors_and_respects_page_content(self):
        import datetime
        from apps.achievements.models import Achievement
        from apps.core.models import NewsItem, PageContent

        PageContent.objects.update_or_create(
            key="updates",
            defaults={
                "title": "Milestones & Honors — Custom",
                "heading": "Milestones & Honors",
                "intro": "Editable intro from admin panel.",
            },
        )
        NewsItem.objects.create(
            date=datetime.date(2026, 4, 1),
            text="Paper accepted at IEEE PECCII 2026.",
            link_url="https://example.org/paper",
            link_label="Read paper",
            is_visible=True,
        )
        NewsItem.objects.create(
            date=datetime.date(2026, 3, 1),
            text="Internal draft update not shown publicly.",
            is_visible=False,
        )
        Achievement.objects.create(
            title="Dean's List Honor",
            issuer="IUBAT",
            date=datetime.date(2025, 12, 1),
            certificate_link="https://example.org/cert",
        )

        res = self.http.get(reverse("updates"))
        self.assertEqual(res.status_code, 200)
        html = res.content.decode("utf-8")
        self.assertIn("Milestones &amp; Honors", html)
        self.assertIn("Editable intro from admin panel.", html)
        self.assertIn("Paper accepted at IEEE PECCII 2026.", html)
        self.assertIn("Read paper", html)
        self.assertNotIn("Internal draft update not shown publicly.", html)
        self.assertIn("Dean&#x27;s List Honor", html)
        self.assertIn("Verify credential", html)

    def test_updates_in_sitemap_and_default_navigation(self):
        from apps.core.defaults import NAV_ITEM_DEFAULTS
        from apps.core.models import HomeSection, NavItem

        keys = [item["key"] for item in NAV_ITEM_DEFAULTS]
        self.assertEqual(keys, ["projects", "research", "updates", "cv", "contact"])
        self.assertFalse(NavItem.objects.filter(key="about").exists())
        self.assertTrue(NavItem.objects.filter(key="updates", is_visible=True).exists())
        self.assertTrue(HomeSection.objects.get(key="about").is_visible)

        res = self.http.get("/sitemap.xml")
        self.assertEqual(res.status_code, 200)
        self.assertIn("/updates/", res.content.decode("utf-8"))

    def test_dashboard_updates_and_honors_full_crud(self):
        from apps.core.models import NewsItem

        self.http.force_login(self.admin)

        # Add via dashboard
        add_res = self.http.post(
            reverse("dashboard_add_news"),
            {
                "date": "2026-05-10",
                "text": "Presented at ICEFronT 2026.",
                "link_url": "https://example.org/icefront",
                "link_label": "Slides",
                "is_visible": "on",
                "next": reverse("dashboard_achievements"),
            },
        )
        self.assertRedirects(add_res, reverse("dashboard_achievements"))
        item = NewsItem.objects.get(text="Presented at ICEFronT 2026.")
        self.assertTrue(item.is_visible)

        # Edit (change text & hide)
        edit_res = self.http.post(
            reverse("dashboard_edit_news", args=[item.id]),
            {
                "date": "2026-05-12",
                "text": "Presented keynote at ICEFronT 2026.",
                "link_url": "",
                "link_label": "",
                "next": reverse("dashboard_achievements"),
            },
        )
        self.assertRedirects(edit_res, reverse("dashboard_achievements"))
        item.refresh_from_db()
        self.assertEqual(item.text, "Presented keynote at ICEFronT 2026.")
        self.assertFalse(item.is_visible)

        # Delete
        del_res = self.http.post(
            reverse("dashboard_delete_news", args=[item.id]),
            {"next": reverse("dashboard_achievements")},
        )
        self.assertRedirects(del_res, reverse("dashboard_achievements"))
        self.assertFalse(NewsItem.objects.filter(id=item.id).exists())

    def test_dashboard_overview_renders_location_referrer_stats_and_bar_chart_height(self):
        from apps.core.models import PageVisit

        PageVisit.objects.create(
            page="home",
            country="Bangladesh",
            city="Dhaka",
            referrer="https://github.com/hijbullahx",
            ip_address="abc123def4567890",
        )
        self.http.force_login(self.admin)
        res = self.http.get(reverse("dashboard"))
        self.assertEqual(res.status_code, 200)
        html = res.content.decode("utf-8")
        self.assertIn("Visitor locations", html)
        self.assertIn("Dhaka, Bangladesh", html)
        self.assertIn("Top referrers", html)
        self.assertIn("https://github.com/hijbullahx", html)
        self.assertIn("h-full flex-1 flex flex-col justify-end", html)

    def test_endorse_page_and_dashboard_testimonial_add_edit_flow(self):
        from apps.contact.models import Feedback

        # Unlisted /endorse/ page renders with noindex and submits pending approval
        res = self.http.get(reverse("endorse"))
        self.assertEqual(res.status_code, 200)
        html = res.content.decode("utf-8")
        self.assertIn('content="noindex, nofollow"', html)

        sub = self.http.post(
            reverse("submit_feedback"),
            {
                "name": "Dr. A. Rahman",
                "profession": "Professor, CSE, IUBAT",
                "email": "rahman@example.edu",
                "comment": "Strong research discipline and reliable systems engineering.",
                "next": f"{reverse('endorse')}?sent=1",
            },
        )
        self.assertRedirects(sub, f"{reverse('endorse')}?sent=1")
        fb = Feedback.objects.get(name="Dr. A. Rahman")
        self.assertFalse(fb.is_visible)

        # Dashboard add & edit testimonial
        self.http.force_login(self.admin)
        add_res = self.http.post(
            reverse("dashboard_add_feedback"),
            {
                "name": "S. Karim",
                "profession": "Tech Lead",
                "comment": "Delivered production Django systems ahead of schedule.",
                "display_order": "1",
                "is_visible": "on",
                "next": reverse("dashboard_testimonials"),
            },
        )
        self.assertRedirects(add_res, reverse("dashboard_testimonials"))
        added = Feedback.objects.get(name="S. Karim")
        self.assertTrue(added.is_visible)

        edit_res = self.http.post(
            reverse("dashboard_edit_feedback", args=[added.id]),
            {
                "name": "S. Karim",
                "profession": "Principal Engineer",
                "comment": "Delivered production Django systems ahead of schedule.",
                "admin_reply": "Thank you!",
                "display_order": "0",
                "is_visible": "on",
                "next": reverse("dashboard_testimonials"),
            },
        )
        self.assertRedirects(edit_res, reverse("dashboard_testimonials"))
        added.refresh_from_db()
        self.assertEqual(added.profession, "Principal Engineer")
        self.assertEqual(added.admin_reply, "Thank you!")

    def test_letter_pdf_upload_on_testimonial_and_achievement_with_privacy_warnings(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from apps.achievements.models import Achievement
        from apps.contact.models import Feedback

        self.http.force_login(self.admin)

        # Dashboard pages display clear confidential LoR / privacy warnings
        t_page = self.http.get(reverse("dashboard_testimonials")).content.decode("utf-8")
        a_page = self.http.get(reverse("dashboard_achievements")).content.decode("utf-8")
        self.assertIn("Do not upload confidential MSc/PhD Letters of Recommendation", t_page)
        self.assertIn("Do not upload confidential reference letters", a_page)

        pdf_bytes = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"
        res_fb = self.http.post(
            reverse("dashboard_add_feedback"),
            {
                "name": "Prof. K. Hasan",
                "profession": "Chair, CSE",
                "comment": "Outstanding academic dedication.",
                "display_order": "0",
                "is_visible": "on",
                "document": SimpleUploadedFile("appreciation.pdf", pdf_bytes, content_type="application/pdf"),
                "next": reverse("dashboard_testimonials"),
            },
        )
        self.assertRedirects(res_fb, reverse("dashboard_testimonials"))
        fb = Feedback.objects.get(name="Prof. K. Hasan")
        self.assertTrue(bool(fb.document))

        res_ach = self.http.post(
            reverse("dashboard_add_achievement"),
            {
                "title": "Best Research Recognition",
                "issuer": "IUBAT",
                "certificate_file": SimpleUploadedFile("recognition.pdf", pdf_bytes, content_type="application/pdf"),
                "next": reverse("dashboard_achievements"),
            },
        )
        self.assertRedirects(res_ach, reverse("dashboard_achievements"))
        ach = Achievement.objects.get(title="Best Research Recognition")
        self.assertTrue(bool(ach.certificate_file))

        # Public pages surface the attached letters
        home_html = self.http.get(reverse("home")).content.decode("utf-8")
        updates_html = self.http.get(reverse("updates")).content.decode("utf-8")
        self.assertIn("View letter", home_html)
        self.assertIn("View certificate / letter", updates_html)

        # Document-only endorsement (empty quote) is accepted cleanly
        res_doc_only = self.http.post(
            reverse("dashboard_add_feedback"),
            {
                "name": "Director, IT Office",
                "profession": "IUBAT",
                "comment": "",
                "display_order": "1",
                "is_visible": "on",
                "document": SimpleUploadedFile("letter_only.pdf", pdf_bytes, content_type="application/pdf"),
                "next": reverse("dashboard_testimonials"),
            },
        )
        self.assertRedirects(res_doc_only, reverse("dashboard_testimonials"))
        self.assertTrue(Feedback.objects.filter(name="Director, IT Office", comment="").exists())

        # Empty quote AND no document is rejected
        res_empty = self.http.post(
            reverse("dashboard_add_feedback"),
            {
                "name": "Empty Entry",
                "comment": "",
                "display_order": "2",
                "next": reverse("dashboard_testimonials"),
            },
            follow=True,
        )
        self.assertFalse(Feedback.objects.filter(name="Empty Entry").exists())
        self.assertTrue(any("quote/endorsement" in str(m).lower() for m in res_empty.context["messages"]))






























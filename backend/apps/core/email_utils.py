import html as html_lib
import logging
import email.utils
import threading
from email.utils import make_msgid, formataddr
from django.conf import settings
from django.core.mail import EmailMultiAlternatives, get_connection
from django.core.mail.utils import DNS_NAME

logger = logging.getLogger(__name__)

# Configure SMTP HELO hostname once at import/startup (never mutated per-send)
_configured_local_host = getattr(settings, "EMAIL_LOCAL_HOSTNAME", "").strip()
if _configured_local_host:
    DNS_NAME._fqdn = _configured_local_host

ADMIN_EMAIL = getattr(settings, "ADMIN_EMAIL", "info@hijbullah.me")
DEFAULT_FROM = getattr(settings, "DEFAULT_FROM_EMAIL", "info@hijbullah.me")
# Format sender name cleanly with RFC 5322 quoted display name
FROM_EMAIL = formataddr(("Md. Taher Bin Omar Hijbullah", DEFAULT_FROM))

# Thread-local last error so concurrent sends never overwrite each other's error state
_email_state = threading.local()


def get_last_email_error() -> str:
    return getattr(_email_state, "last_error", "")


def dispatch_email_async(func, *args, **kwargs):
    """
    Non-blocking email dispatch for public form submissions (P2-3).
    In production (`EMAIL_ASYNC_SEND=True`), registers a `transaction.on_commit`
    hook that spawns a daemon thread (closing DB connections on exit) so slow
    SMTP servers never block the visitor's HTTP response.
    During tests (`EMAIL_ASYNC_SEND=False`), runs synchronously for deterministic
    `mail.outbox` assertions.
    """
    if not getattr(settings, "EMAIL_ASYNC_SEND", False):
        return func(*args, **kwargs)

    from django.db import close_old_connections, transaction

    def _run_in_thread():
        def _target():
            try:
                func(*args, **kwargs)
            except Exception:
                logger.exception("Unhandled error in background email dispatch (%s)", getattr(func, "__name__", func))
            finally:
                close_old_connections()

        t = threading.Thread(
            target=_target,
            name=f"mail-{getattr(func, '__name__', 'async')}",
            daemon=True,
        )
        t.start()
        return t

    transaction.on_commit(_run_in_thread)
    return None


def _clean_subject_part(value: str, max_len: int = 80) -> str:
    """Collapse whitespace/newlines to single spaces and truncate for safe email subjects."""
    return " ".join(str(value or "").split())[:max_len]


def _send_clean_email(
    subject: str,
    text_content: str,
    html_content: str,
    to_email: str,
    reply_to: str = None,
    from_email: str = None,
    is_direct_mail: bool = False,
    attachments: list = None
):
    """
    Sends email using EmailMultiAlternatives with anti-spam compliance:
    - Quotes sender display name using formataddr for strict RFC 5322 compliance
    - Generates domain-aligned Message-ID for SPF/DKIM verification
    - Adds RFC 2822 localized Date header
    - Omits bot suppression headers on direct human correspondence
    - Includes crisp plaintext fallback
    - Reads Django settings loaded once at startup (no per-send dotenv or DNS_NAME mutation)
    """
    _email_state.last_error = ""
    try:
        active_email = get_contact_email()
        sender_raw = from_email or active_email or DEFAULT_FROM
        if "<" not in sender_raw:
            sender = formataddr(("Md. Taher Bin Omar Hijbullah", sender_raw))
        else:
            sender = sender_raw

        reply_target = reply_to or active_email or ADMIN_EMAIL

        domain = sender_raw.split("@")[-1].replace(">", "").strip() if "@" in sender_raw else "hijbullah.me"
        msg_id = make_msgid(domain=domain)
        msg_date = email.utils.formatdate(localtime=True)

        headers = {
            "Message-ID": msg_id,
            "Date": msg_date,
            "X-Entity-Ref-ID": msg_id,
        }

        # Automated notifications use suppression; direct human correspondence must NOT include bot headers
        if not is_direct_mail:
            headers["X-Auto-Response-Suppress"] = "All"

        backend_name = getattr(settings, "EMAIL_BACKEND", "django.core.mail.backends.smtp.EmailBackend")
        host = getattr(settings, "EMAIL_HOST", "mail.hijbullah.me")
        port = int(getattr(settings, "EMAIL_PORT", 465))
        use_ssl = getattr(settings, "EMAIL_USE_SSL", True)
        use_tls = getattr(settings, "EMAIL_USE_TLS", False)
        user = getattr(settings, "EMAIL_HOST_USER", "info@hijbullah.me")
        password = getattr(settings, "EMAIL_HOST_PASSWORD", "")

        conn = get_connection(
            backend=backend_name,
            host=host,
            port=port,
            username=user,
            password=password,
            use_ssl=use_ssl,
            use_tls=use_tls,
            timeout=20,
        )

        clean_subject = _clean_subject_part(subject, max_len=200) or "(No Subject)"

        msg = EmailMultiAlternatives(
            subject=clean_subject,
            body=text_content,
            from_email=sender,
            to=[to_email],
            reply_to=[reply_target] if reply_target else None,
            headers=headers,
            connection=conn,
        )
        if html_content:
            msg.attach_alternative(html_content, "text/html")

        if attachments:
            for item in attachments:
                try:
                    if hasattr(item, "read"):
                        # Django UploadedFile or file-like object
                        filename = getattr(item, "name", "attachment")
                        content = item.read()
                        content_type = getattr(item, "content_type", "application/octet-stream")
                        msg.attach(filename, content, content_type)
                    elif isinstance(item, (tuple, list)) and len(item) >= 2:
                        filename = item[0]
                        content = item[1]
                        mimetype = item[2] if len(item) > 2 else "application/octet-stream"
                        msg.attach(filename, content, mimetype)
                except Exception as att_err:
                    logger.warning("Could not attach file to email: %s", att_err)

        msg.send(fail_silently=False)
        return True
    except Exception as e:
        _email_state.last_error = str(e)
        logger.exception("Failed sending email '%s' to %s: %s", subject, to_email, e)
        return False


def get_contact_email():
    try:
        from apps.contact.models import get_active_primary_email
        return get_active_primary_email()
    except Exception:
        return getattr(settings, "ADMIN_EMAIL", "info@hijbullah.me")


def _wrap_html_email(badge_text: str, heading: str, lead_text: str, content_card_html: str, cta_text: str = "Explore Projects & Research →", cta_url: str = "https://hijbullah.me/projects/") -> str:
    """Wraps content in a clean, spam-filter-friendly responsive email layout."""
    from apps.core.defaults import OWNER_NAME_DEFAULT, SITE_SETTING_DEFAULTS
    from apps.core.site_content import get_site_content_bundle

    bundle = get_site_content_bundle()
    site_setting = bundle.get("global_site_setting")
    owner_name = (getattr(site_setting, "site_title", "") or OWNER_NAME_DEFAULT).strip()
    signature_title = (
        getattr(site_setting, "email_signature_title", "")
        or getattr(site_setting, "job_title", "")
        or SITE_SETTING_DEFAULTS["job_title"]
    ).strip()

    contact_email = html_lib.escape(get_contact_email())
    safe_heading = html_lib.escape(heading or "")
    safe_owner_name = html_lib.escape(owner_name)
    safe_signature_title = html_lib.escape(signature_title)
    lead_html = (
        f'<p style="font-size: 14px; line-height: 1.6; color: #475569; margin: 0 0 20px 0;">{lead_text}</p>'
        if lead_text
        else ""
    )
    return f"""<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{safe_heading}</title>
</head>
<body style="margin: 0; padding: 0; background-color: #f1f5f9; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; color: #1e293b;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background-color: #f1f5f9; padding: 30px 15px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" style="max-width: 580px; background: #ffffff; border-radius: 12px; border: 1px solid #e2e8f0; box-shadow: 0 4px 20px rgba(0,0,0,0.06); overflow: hidden;">
          <!-- Header Bar -->
          <tr>
            <td style="padding: 24px 32px; background: #0c0e10; border-bottom: 2px solid #0f766e;">
              <table role="presentation" width="100%">
                <tr>
                  <td>
                    <div style="font-size: 18px; font-weight: 700; color: #ffffff; letter-spacing: -0.3px;">
                      {safe_owner_name}
                    </div>
                    <div style="font-size: 11px; font-weight: 500; color: #9aa3ad; margin-top: 3px;">
                      {safe_signature_title}
                    </div>
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- Main Content Body -->
          <tr>
            <td style="padding: 32px;">
              <div style="display: inline-block; padding: 4px 12px; border-radius: 20px; background: #ecfdf5; border: 1px solid #a7f3d0; color: #0f766e; font-size: 12px; font-weight: 700; margin-bottom: 18px;">
                &#10003; {badge_text}
              </div>
              
              <h1 style="font-size: 20px; font-weight: 700; color: #0f172a; margin: 0 0 14px 0; line-height: 1.4;">
                {safe_heading}
              </h1>
              
              {lead_html}

              {content_card_html}

              <div style="text-align: center; margin: 24px 0;">
                <a href="{cta_url}" style="display: inline-block; background: #0284c7; color: #ffffff; text-decoration: none; font-size: 13px; font-weight: 700; padding: 12px 28px; border-radius: 8px; box-shadow: 0 2px 8px rgba(2, 132, 199, 0.25);">
                  {cta_text}
                </a>
              </div>

              <!-- Sign-off & Direct Contact -->
              <div style="border-top: 1px solid #e2e8f0; padding-top: 20px; margin-top: 24px;">
                <div style="font-size: 14px; font-weight: 700; color: #0f172a;">{safe_owner_name}</div>
                <div style="font-size: 12px; color: #64748b; margin-top: 2px;">{safe_signature_title}</div>
                <div style="font-size: 12px; color: #0f766e; margin-top: 4px;">
                  <a href="mailto:{contact_email}" style="color: #0f766e; text-decoration: none;">{contact_email}</a> &bull; 
                  <a href="https://hijbullah.me" style="color: #0f766e; text-decoration: none;">hijbullah.me</a>
                </div>
              </div>
            </td>
          </tr>

          <!-- Footer -->
          <tr>
            <td style="padding: 16px 32px; background: #f8fafc; border-top: 1px solid #e2e8f0; text-align: center; font-size: 11px; color: #64748b;">
              &copy; 2026 {safe_owner_name}. You are receiving this confirmation because a message was submitted on <a href="https://hijbullah.me" style="color: #0f766e; text-decoration: none;">hijbullah.me</a>.
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


def send_transmission_acknowledgment(
    name: str,
    email: str,
    subject: str,
    message: str,
    inquiry_type: str = "general",
    budget: str = "",
    timeline: str = "",
):
    """
    Sends an HTML-escaped plain-text auto-reply from EmailTemplate (never echoing
    visitor message text) and an admin notification email, honoring SiteSetting toggles.
    """
    from apps.core.defaults import EMAIL_TEMPLATE_DEFAULTS, OWNER_NAME_DEFAULT, SITE_SETTING_DEFAULTS
    from apps.core.site_content import get_site_content_bundle

    bundle = get_site_content_bundle()
    site_setting = bundle.get("global_site_setting")
    email_templates = bundle.get("site_email_templates") or {}
    contact_email = get_contact_email()

    owner_name = (getattr(site_setting, "site_title", "") or OWNER_NAME_DEFAULT).strip()
    job_title = (
        getattr(site_setting, "email_signature_title", "")
        or getattr(site_setting, "job_title", "")
        or SITE_SETTING_DEFAULTS["job_title"]
    ).strip()
    send_autoreply = getattr(site_setting, "send_visitor_autoreply", True) if site_setting else True
    notify_admin = getattr(site_setting, "notify_admin_on_contact", True) if site_setting else True

    clean_type = (inquiry_type or "general").strip().lower()
    tpl_key = f"contact_{clean_type}"
    tpl_obj = email_templates.get(tpl_key) or email_templates.get("contact_general")

    if email and send_autoreply:
        tpl_enabled = getattr(tpl_obj, "is_enabled", True) if tpl_obj else True
        if tpl_enabled:
            ctx = {
                "name": name or "there",
                "owner_name": owner_name,
                "job_title": job_title,
                "site_url": "https://hijbullah.me",
                "contact_email": contact_email,
            }
            if tpl_obj is not None:
                auto_subject, plain = tpl_obj.render_safe(ctx)
            else:
                default_tpl = EMAIL_TEMPLATE_DEFAULTS.get(tpl_key, EMAIL_TEMPLATE_DEFAULTS["contact_general"])
                auto_subject = _clean_subject_part(default_tpl["subject"].format(**ctx), 180)
                plain = default_tpl["body_text"].format(**ctx)

            escaped_paragraphs = "".join(
                f'<p style="font-size: 14px; line-height: 1.6; color: #475569; margin: 0 0 12px 0;">'
                f"{html_lib.escape(para).replace(chr(10), '<br>')}</p>"
                for para in plain.split("\n\n")
                if para.strip()
            )
            html = _wrap_html_email(
                badge_text="Message Received",
                heading=f"Hello {name or 'there'}, thank you for reaching out.",
                lead_text="",
                content_card_html=escaped_paragraphs,
                cta_text="View Projects →",
                cta_url="https://hijbullah.me/projects/",
            )
            _send_clean_email(
                subject=auto_subject or f"Message received — {owner_name}",
                text_content=plain,
                html_content=html,
                to_email=email,
                reply_to=ADMIN_EMAIL,
            )

    if notify_admin:
        extra_lines = [f"Inquiry Type: {clean_type}"]
        if budget:
            extra_lines.append(f"Budget: {budget}")
        if timeline:
            extra_lines.append(f"Timeline: {timeline}")
        extra_block = "\n".join(extra_lines)
        admin_plain = (
            f"New contact form submission on hijbullah.me:\n\n"
            f"From: {name} ({email})\n"
            f"{extra_block}\n"
            f"Subject: {subject}\n\n"
            f"Message:\n{message}\n"
        )
        _send_clean_email(
            subject=f"[Portfolio Contact] {_clean_subject_part(subject or 'Inquiry')} from {_clean_subject_part(name)}",
            text_content=admin_plain,
            html_content="",
            to_email=ADMIN_EMAIL,
            reply_to=email or ADMIN_EMAIL,
        )


def send_hire_acknowledgment(name: str, email: str, work_details: str, proposed_rate: float, rate_type: str, duration: str, message: str, currency: str = "USD"):
    """Sends confirmation for engagement/hire proposals."""
    curr = (currency or "USD").upper()
    symbol = "৳" if curr == "BDT" else "$"
    rate_str = f"{symbol}{proposed_rate:,.2f} {curr} ({rate_type})" if proposed_rate > 0 else "Negotiable / Project-based"
    if email:
        html = _wrap_html_email(
            badge_text="Proposal Received",
            heading=f"Thank you {name or 'there'}, your collaboration proposal has been received.",
            lead_text="Thanks, I received your proposal and will review it and reply soon.",
            content_card_html="",
            cta_text="View AI Lab Experiments →",
            cta_url="https://hijbullah.me/ai-ml/"
        )
        plain = (
            f"Hello {name or 'there'},\n\n"
            f"Thanks, I received your collaboration proposal and will review it and reply soon.\n\n"
            f"Best regards,\n"
            f"Md. Taher Bin Omar Hijbullah\n"
            f"https://hijbullah.me"
        )
        _send_clean_email(
            subject="Collaboration Proposal Received - Taher Hijbullah",
            text_content=plain,
            html_content=html,
            to_email=email,
            reply_to=ADMIN_EMAIL,
        )

    # Admin alert
    admin_plain = (
        f"New engagement proposal on HijbullahHub:\n\n"
        f"Client: {name} ({email})\n"
        f"Scope: {work_details}\n"
        f"Rate: {rate_str}\n"
        f"Duration: {duration}\n\n"
        f"Details:\n{message}\n"
    )
    _send_clean_email(
        subject=f"[New Client Proposal] from {_clean_subject_part(name or 'Visitor')}",
        text_content=admin_plain,
        html_content="",
        to_email=ADMIN_EMAIL,
        reply_to=email or ADMIN_EMAIL,
    )


def send_acquisition_acknowledgment(email: str, phone: str, message: str, project_title: str):
    """Sends confirmation for project acquisition inquiries."""
    if email:
        safe_title = html_lib.escape(project_title or "")
        html = _wrap_html_email(
            badge_text="Acquisition Inquiry Received",
            heading="Project acquisition inquiry confirmed.",
            lead_text=f"Thanks, I received your inquiry regarding <strong>{safe_title}</strong> and will reply soon.",
            content_card_html="",
            cta_text="Explore More Projects →",
            cta_url="https://hijbullah.me/projects/"
        )
        plain = (
            f"Hello,\n\n"
            f"Thanks, I received your inquiry regarding '{project_title}' and will reply soon.\n\n"
            f"Best regards,\n"
            f"Md. Taher Bin Omar Hijbullah\n"
            f"https://hijbullah.me"
        )
        _send_clean_email(
            subject=f"Inquiry Received: {_clean_subject_part(project_title)} - Taher Hijbullah",
            text_content=plain,
            html_content=html,
            to_email=email,
            reply_to=ADMIN_EMAIL,
        )

    # Admin alert
    admin_plain = (
        f"New project acquisition inquiry on HijbullahHub:\n\n"
        f"Project: {project_title}\n"
        f"Email: {email}\n"
        f"Phone: {phone}\n\n"
        f"Message:\n{message}\n"
    )
    _send_clean_email(
        subject=f"[Project Acquisition] {_clean_subject_part(project_title)}",
        text_content=admin_plain,
        html_content="",
        to_email=ADMIN_EMAIL,
        reply_to=email or ADMIN_EMAIL,
    )


def send_research_acknowledgment(email: str, message: str, research_title: str):
    """Sends confirmation for research contribution proposals."""
    if email:
        safe_title = html_lib.escape(research_title or "")
        html = _wrap_html_email(
            badge_text="Research Inquiry Received",
            heading="Research contribution request acknowledged.",
            lead_text=f"Thanks, I received your inquiry regarding <strong>{safe_title}</strong> and will reply soon.",
            content_card_html="",
            cta_text="View Research Papers →",
            cta_url="https://hijbullah.me/research/"
        )
        plain = (
            f"Hello,\n\n"
            f"Thanks, I received your inquiry regarding '{research_title}' and will reply soon.\n\n"
            f"Best regards,\n"
            f"Md. Taher Bin Omar Hijbullah\n"
            f"https://hijbullah.me"
        )
        _send_clean_email(
            subject=f"Research Collaboration: {_clean_subject_part(research_title)} - Taher Hijbullah",
            text_content=plain,
            html_content=html,
            to_email=email,
            reply_to=ADMIN_EMAIL,
        )

    # Admin alert
    admin_plain = (
        f"New research collaboration inquiry on HijbullahHub:\n\n"
        f"Paper: {research_title}\n"
        f"Email: {email}\n\n"
        f"Message:\n{message}\n"
    )
    _send_clean_email(
        subject=f"[Research Collaboration] {_clean_subject_part(research_title)}",
        text_content=admin_plain,
        html_content="",
        to_email=ADMIN_EMAIL,
        reply_to=email or ADMIN_EMAIL,
    )


def send_feedback_acknowledgment(name: str, email: str, profession: str, rating: int, comment: str):
    """Sends thank-you email to reviewer if email is provided, and alerts the administrator."""
    if email:
        html = _wrap_html_email(
            badge_text="Feedback Received",
            heading=f"Thank you for your feedback, {name or 'there'}!",
            lead_text="Thanks, I received your feedback and appreciate you taking the time to share it.",
            content_card_html="",
            cta_text="Explore Projects →",
            cta_url="https://hijbullah.me/projects/"
        )
        plain = (
            f"Hello {name or 'there'},\n\n"
            f"Thanks, I received your feedback and appreciate you taking the time to share it.\n\n"
            f"Best regards,\n"
            f"Md. Taher Bin Omar Hijbullah\n"
            f"https://hijbullah.me"
        )
        _send_clean_email(
            subject="Thank You for Your Feedback - Taher Hijbullah",
            text_content=plain,
            html_content=html,
            to_email=email,
            reply_to=ADMIN_EMAIL,
        )

    # Admin alert
    admin_plain = (
        f"New review submitted on HijbullahHub:\n\n"
        f"Name: {name}\n"
        f"Email: {email or 'Not provided'}\n"
        f"Profession: {profession}\n"
        f"Rating: {rating}/5 Stars\n\n"
        f"Comment:\n{comment}\n"
    )
    _send_clean_email(
        subject=f"[New Review] {rating} Stars from {_clean_subject_part(name)}",
        text_content=admin_plain,
        html_content="",
        to_email=ADMIN_EMAIL,
        reply_to=email or ADMIN_EMAIL,
    )


def send_monthly_analytics_report_email(to_email: str = None) -> bool:
    """
    Compiles real-time 30-day analytics data from the live database
    and dispatches an executive HTML summary report to info@hijbullah.me.
    """
    from collections import Counter
    from django.utils import timezone
    import datetime
    from django.db.models import Count
    from apps.core.models import PageVisit
    from apps.contact.models import Contact, Feedback
    from apps.hire.models import HireRequest

    target = to_email or ADMIN_EMAIL
    now = timezone.localtime(timezone.now())
    start_date = now - datetime.timedelta(days=30)
    month_name = now.strftime("%B %Y")

    # 1. Real Database Queries
    monthly_qs = PageVisit.objects.filter(timestamp__gte=start_date)
    monthly_visits = monthly_qs.count()
    total_visits = PageVisit.objects.count()

    # Group in Python with localtime() so cPanel MySQL without timezone tables never yields NULL
    monthly_dates = Counter(
        timezone.localtime(ts).date()
        for ts in monthly_qs.values_list("timestamp", flat=True)
        if ts is not None
    )
    if monthly_dates:
        peak_date, peak_count = max(monthly_dates.items(), key=lambda item: (item[1], item[0]))
        peak_day_str = peak_date.strftime("%d %b %Y")
    else:
        peak_day_str = "No peak day"
        peak_count = 0

    top_locations = list(
        PageVisit.objects.filter(timestamp__gte=start_date)
        .values("country")
        .annotate(count=Count("id"))
        .order_by("-count")[:5]
    )

    top_pages = list(
        PageVisit.objects.filter(timestamp__gte=start_date)
        .values("page")
        .annotate(count=Count("id"))
        .order_by("-count")[:5]
    )

    monthly_contacts = Contact.objects.filter(timestamp__gte=start_date).count()
    monthly_hires = HireRequest.objects.filter(created_at__gte=start_date).count()
    monthly_feedbacks = Feedback.objects.filter(created_at__gte=start_date).count()

    # Determine top location name
    top_loc_name = "Direct / Local"
    if top_locations:
        first = top_locations[0]["country"]
        top_loc_name = "Local / Direct" if first in ["", "Unknown"] else first

    # Format locations HTML rows
    loc_rows = ""
    for loc in top_locations:
        c_name = "Local / Direct" if loc["country"] in ["", "Unknown"] else loc["country"]
        loc_rows += f"""
        <tr>
          <td style="padding: 8px 12px; border-bottom: 1px solid #f1f5f9; font-size: 13px; color: #334155;">{c_name}</td>
          <td style="padding: 8px 12px; border-bottom: 1px solid #f1f5f9; font-size: 13px; font-weight: 700; color: #0284c7; text-align: right;">{loc['count']}</td>
        </tr>
        """
    if not loc_rows:
        loc_rows = "<tr><td colspan='2' style='padding: 10px; font-size: 12px; color: #94a3b8; text-align: center;'>No visits logged this month</td></tr>"

    # Format top pages HTML rows
    page_rows = ""
    for p in top_pages:
        page_rows += f"""
        <tr>
          <td style="padding: 8px 12px; border-bottom: 1px solid #f1f5f9; font-size: 13px; font-family: monospace; color: #0284c7;">/{p['page']}</td>
          <td style="padding: 8px 12px; border-bottom: 1px solid #f1f5f9; font-size: 13px; font-weight: 700; color: #334155; text-align: right;">{p['count']}</td>
        </tr>
        """
    if not page_rows:
        page_rows = "<tr><td colspan='2' style='padding: 10px; font-size: 12px; color: #94a3b8; text-align: center;'>No page visit logs</td></tr>"

    # Build Content Card
    card_html = f"""
    <!-- 4 Key Stat Metric Boxes -->
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin-bottom: 24px;">
      <tr>
        <td width="48%" style="background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 16px; vertical-align: top;">
          <div style="font-size: 11px; font-weight: 700; text-transform: uppercase; color: #64748b; letter-spacing: 0.5px;">Monthly Visits (30d)</div>
          <div style="font-size: 24px; font-weight: 800; color: #0284c7; margin-top: 4px;">{monthly_visits}</div>
          <div style="font-size: 11px; color: #94a3b8; margin-top: 2px;">All-time: {total_visits} visits</div>
        </td>
        <td width="4%"></td>
        <td width="48%" style="background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 16px; vertical-align: top;">
          <div style="font-size: 11px; font-weight: 700; text-transform: uppercase; color: #64748b; letter-spacing: 0.5px;">Peak Traffic Day</div>
          <div style="font-size: 18px; font-weight: 800; color: #0f172a; margin-top: 4px;">{peak_day_str}</div>
          <div style="font-size: 11px; color: #059669; font-weight: 600; margin-top: 2px;">{peak_count} page views on peak day</div>
        </td>
      </tr>
      <tr><td colspan="3" height="12"></td></tr>
      <tr>
        <td width="48%" style="background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 16px; vertical-align: top;">
          <div style="font-size: 11px; font-weight: 700; text-transform: uppercase; color: #64748b; letter-spacing: 0.5px;">Top Visitor Origin</div>
          <div style="font-size: 18px; font-weight: 800; color: #0f172a; margin-top: 4px;">{top_loc_name}</div>
          <div style="font-size: 11px; color: #64748b; margin-top: 2px;">IP Network Verified</div>
        </td>
        <td width="4%"></td>
        <td width="48%" style="background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 16px; vertical-align: top;">
          <div style="font-size: 11px; font-weight: 700; text-transform: uppercase; color: #64748b; letter-spacing: 0.5px;">Inquiries & Leads</div>
          <div style="font-size: 24px; font-weight: 800; color: #7c3aed; margin-top: 4px;">{monthly_contacts + monthly_hires}</div>
          <div style="font-size: 11px; color: #64748b; margin-top: 2px;">{monthly_contacts} contacts • {monthly_hires} proposals</div>
        </td>
      </tr>
    </table>

    <!-- Locations & Pages Table -->
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin-bottom: 20px;">
      <tr>
        <td width="48%" style="vertical-align: top;">
          <div style="font-size: 13px; font-weight: 700; color: #0f172a; margin-bottom: 8px;">Top Visitor Locations</div>
          <table width="100%" style="border-collapse: collapse; background: #ffffff; border: 1px solid #e2e8f0; border-radius: 6px;">
            {loc_rows}
          </table>
        </td>
        <td width="4%"></td>
        <td width="48%" style="vertical-align: top;">
          <div style="font-size: 13px; font-weight: 700; color: #0f172a; margin-bottom: 8px;">Top Visited Pages</div>
          <table width="100%" style="border-collapse: collapse; background: #ffffff; border: 1px solid #e2e8f0; border-radius: 6px;">
            {page_rows}
          </table>
        </td>
      </tr>
    </table>
    """

    subject = f"[Monthly Analytics Report] Portfolio Page Views - {month_name}"
    html = _wrap_html_email(
        badge_text=f"Monthly Analytics &bull; {month_name}",
        heading="Portfolio Monthly Analytics Report",
        lead_text=f"Here is your automated monthly summary for <strong>hijbullah.me</strong> compiled from anonymous page views over the past 30 days.",
        content_card_html=card_html,
        cta_text="Open Dashboard →",
        cta_url="https://hijbullah.me/dashboard/"
    )

    plain = (
        f"Portfolio Monthly Analytics Report - {month_name}\n\n"
        f"30-Day Page Views: {monthly_visits} (All-Time: {total_visits})\n"
        f"Peak Traffic Day: {peak_day_str} ({peak_count} page views)\n"
        f"Top Origin Location: {top_loc_name}\n"
        f"New Contacts: {monthly_contacts}\n"
        f"New Hire Proposals: {monthly_hires}\n"
        f"New Client Reviews: {monthly_feedbacks}\n\n"
        f"View Full Dashboard: https://hijbullah.me/dashboard/\n"
    )

    return _send_clean_email(
        subject=subject,
        text_content=plain,
        html_content=html,
        to_email=target,
        reply_to=ADMIN_EMAIL,
    )


def send_proposal_custom_reply(
    name: str,
    to_email: str,
    subject: str,
    reply_message: str,
    work_details: str = "",
    rate_info: str = "",
    duration: str = ""
) -> bool:
    """
    Sends a direct reply from the admin/system email to a client's proposal.
    Wraps the message in an executive, branded HTML email while keeping clean plaintext fallback.
    """
    if not to_email:
        return False

    ref_card = ""
    if work_details:
        meta_bits = []
        if rate_info:
            meta_bits.append(f"<strong>Budget / Rate:</strong> {html_lib.escape(str(rate_info))}")
        if duration:
            meta_bits.append(f"<strong>Timeline:</strong> {html_lib.escape(str(duration))}")
        meta_html = f"<div style='font-size: 12px; color: #64748b; margin-top: 4px;'>{' &bull; '.join(meta_bits)}</div>" if meta_bits else ""

        ref_card = f"""
        <div style="background: #f8fafc; border-left: 3px solid #06b6d4; border-radius: 6px; padding: 12px 16px; margin-bottom: 20px;">
          <div style="font-size: 11px; color: #0891b2; font-weight: 700; text-transform: uppercase; letter-spacing: 0.5px; margin-bottom: 3px;">In Reference To Proposal</div>
          <div style="font-size: 13px; font-weight: 600; color: #0f172a;">{html_lib.escape(str(work_details))}</div>
          {meta_html}
        </div>
        """

    paragraphs = [p.strip() for p in reply_message.split("\n") if p.strip()]
    if not paragraphs:
        paragraphs = [reply_message.strip()]
    escaped_paragraphs = [html_lib.escape(p).replace("\n", "<br>") for p in paragraphs]
    body_html = "".join([f"<p style='font-size: 14px; line-height: 1.7; color: #334155; margin: 0 0 14px 0;'>{p}</p>" for p in escaped_paragraphs])

    card_content = f"{ref_card}{body_html}"

    html = _wrap_html_email(
        badge_text="Executive Response",
        heading=subject,
        lead_text=f"Dear {html_lib.escape(name or 'Colleague')},",
        content_card_html=card_content,
        cta_text="View Interactive Portfolio →",
        cta_url="https://hijbullah.me"
    )

    plain = (
        f"Dear {name},\n\n"
        f"{reply_message}\n\n"
        f"--- In Reference To Proposal ---\n"
        f"Project / Scope: {work_details}\n"
    )
    if rate_info:
        plain += f"Budget / Rate: {rate_info}\n"
    if duration:
        plain += f"Duration: {duration}\n"
    plain += (
        f"\nBest regards,\n"
        f"Md. Taher Bin Omar Hijbullah\n"
        f"Python / Django Developer • AI/ML Enthusiast • Research Enthusiast\n"
        f"https://hijbullah.me\n"
    )

    return _send_clean_email(
        subject=subject,
        text_content=plain,
        html_content=html,
        to_email=to_email,
        reply_to=ADMIN_EMAIL,
    )


def send_contact_custom_reply(
    name: str,
    to_email: str,
    subject: str,
    reply_message: str,
    original_subject: str = "",
    original_message: str = ""
) -> bool:
    """Sends a direct response email to a general inquiry transmission."""
    if not to_email:
        return False

    import html as html_lib
    ref_card = ""
    if original_subject or original_message:
        esc_orig_sub = html_lib.escape(original_subject)
        esc_orig_msg = html_lib.escape(original_message)
        ref_card = f"""
        <div style="background: #f8fafc; border-left: 3px solid #06b6d4; border-radius: 6px; padding: 12px 16px; margin-bottom: 20px;">
          <div style="font-size: 11px; color: #0891b2; font-weight: 700; text-transform: uppercase; letter-spacing: 0.5px; margin-bottom: 3px;">In Reference To Transmission: {esc_orig_sub}</div>
          {f'<div style="font-size: 12px; color: #64748b; margin-top: 4px; font-style: italic;">&ldquo;{esc_orig_msg}&rdquo;</div>' if esc_orig_msg else ''}
        </div>
        """

    paragraphs = [p.strip() for p in reply_message.split("\n") if p.strip()]
    if not paragraphs:
        paragraphs = [reply_message.strip()]
    escaped_paragraphs = [html_lib.escape(p).replace("\n", "<br>") for p in paragraphs]
    body_html = "".join([f"<p style='font-size: 14px; line-height: 1.7; color: #334155; margin: 0 0 14px 0;'>{p}</p>" for p in escaped_paragraphs])

    card_content = f"{ref_card}{body_html}"

    html = _wrap_html_email(
        badge_text="Executive Response",
        heading=subject,
        lead_text=f"Dear {html_lib.escape(name or 'Colleague')},",
        content_card_html=card_content,
        cta_text="View Interactive Portfolio →",
        cta_url="https://hijbullah.me"
    )

    plain = (
        f"Dear {name},\n\n"
        f"{reply_message}\n\n"
        f"--- In Reference To Your Message ---\n"
        f"Subject: {original_subject}\n"
        f"{original_message}\n\n"
        f"Best regards,\n"
        f"Md. Taher Bin Omar Hijbullah\n"
        f"Python / Django Developer • AI/ML Enthusiast • Research Enthusiast\n"
        f"https://hijbullah.me\n"
    )

    return _send_clean_email(
        subject=subject,
        text_content=plain,
        html_content=html,
        to_email=to_email,
        reply_to=ADMIN_EMAIL,
    )


def _wrap_direct_email_html(
    subject: str,
    message_body: str,
    recipient_name: str = "",
    github_url: str = "https://github.com/hijbullahx",
    linkedin_url: str = "https://www.linkedin.com/in/hijbullah/",
    phone_display: str = "",
    phone_url: str = "",
    contact_email: str = "info@hijbullah.me"
) -> str:
    """
    Renders a clean, natural business email layout matching desktop/mobile client typography.
    Omits newsletter banners, badges, and marketing CTA buttons to ensure maximum inbox deliverability.
    """
    import html as html_lib
    paragraphs = [p.strip() for p in message_body.split("\n") if p.strip()]
    if not paragraphs:
        paragraphs = [message_body.strip()]
    escaped_paragraphs = [html_lib.escape(p).replace("\n", "<br>") for p in paragraphs]

    greeting_html = f"<p style='margin: 0 0 16px 0; font-size: 15px; color: #1f2937;'>Hello {html_lib.escape(recipient_name)},</p>" if recipient_name else ""
    body_paragraphs_html = "".join([f"<p style='margin: 0 0 16px 0; font-size: 15px; line-height: 1.65; color: #1f2937;'>{p}</p>" for p in escaped_paragraphs])

    phone_badge_html = ""
    if phone_display:
        phone_href = phone_url or f"tel:{phone_display}"
        phone_badge_html = f"<span style='display: inline-block; margin-right: 14px;'><strong>Phone:</strong> <a href='{phone_href}' style='color: #0284c7; text-decoration: none;'>{html_lib.escape(phone_display)}</a></span>"

    return f"""<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{html_lib.escape(subject)}</title>
</head>
<body style="margin: 0; padding: 24px 16px; background-color: #ffffff; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; color: #1f2937; line-height: 1.65; font-size: 15px;">
  <div style="max-width: 600px; margin: 0 auto;">
    {greeting_html}
    {body_paragraphs_html}

    <div style="margin-top: 32px; padding-top: 18px; border-top: 1px solid #e5e7eb; color: #374151;">
      <div style="font-weight: 700; color: #111827; font-size: 15px; letter-spacing: -0.2px;">Md. Taher Bin Omar Hijbullah</div>
      <div style="color: #0284c7; font-size: 13px; font-weight: 500; margin-top: 2px;">Python / Django Developer &bull; AI/ML Enthusiast &bull; Research Enthusiast</div>
      <div style="margin-top: 10px; font-size: 12px; color: #4b5563; line-height: 1.9;">
        <span style="display: inline-block; margin-right: 14px;"><strong>Portfolio:</strong> <a href="https://hijbullah.me" style="color: #0284c7; text-decoration: none;">hijbullah.me</a></span>
        <span style="display: inline-block; margin-right: 14px;"><strong>Email:</strong> <a href="mailto:{contact_email}" style="color: #0284c7; text-decoration: none;">{contact_email}</a></span>
        <span style="display: inline-block; margin-right: 14px;"><strong>GitHub:</strong> <a href="{github_url}" style="color: #0284c7; text-decoration: none;">github.com/hijbullahx</a></span>
        <span style="display: inline-block; margin-right: 14px;"><strong>LinkedIn:</strong> <a href="{linkedin_url}" style="color: #0284c7; text-decoration: none;">linkedin.com/in/hijbullah</a></span>
        {phone_badge_html}
      </div>
    </div>
  </div>
</body>
</html>"""


def send_direct_custom_email(
    to_email: str,
    subject: str,
    message_body: str,
    recipient_name: str = "",
    attachments: list = None
) -> bool:
    """
    Direct mail dispatch engine for admin panel.
    Sends standard outbound email from the integrated email (info@hijbullah.me)
    with the administrator's verified profile channels (Portfolio, GitHub, LinkedIn, WhatsApp/Phone, Email)
    automatically appended to both HTML and plaintext versions.
    """
    if not to_email:
        return False

    contact_email = get_contact_email()

    # Query active social profiles dynamically
    github_url = "https://github.com/hijbullahx"
    linkedin_url = "https://www.linkedin.com/in/hijbullah/"
    phone_display = None
    phone_url = None

    try:
        from apps.contact.models import ContactProfile
        from django.db.models import Q
        gh_profile = ContactProfile.objects.filter(is_active=True).filter(
            Q(icon_type="github") | Q(link__icontains="github.com") | Q(title__icontains="github")
        ).first()
        if gh_profile:
            github_url = gh_profile.formatted_link or gh_profile.link

        li_profile = ContactProfile.objects.filter(is_active=True).filter(
            Q(icon_type="linkedin") | Q(link__icontains="linkedin.com") | Q(title__icontains="linkedin")
        ).first()
        if li_profile:
            linkedin_url = li_profile.formatted_link or li_profile.link

        phone_profile = ContactProfile.objects.filter(is_active=True).filter(
            Q(icon_type__in=["phone", "whatsapp"]) | Q(link__icontains="wa.me") | Q(link__startswith="tel:")
        ).first()
        if phone_profile:
            phone_display = phone_profile.display_phone_number or phone_profile.title
            phone_url = phone_profile.formatted_link or phone_profile.link
    except Exception as e:
        logger.warning("Could not query dynamic ContactProfile for email signature: %s", e)

    greeting_text = f"Hello {recipient_name}," if recipient_name else ""
    phone_plain = f"\nPhone: {phone_display}" if phone_display else ""

    html = _wrap_direct_email_html(
        subject=subject,
        message_body=message_body,
        recipient_name=recipient_name,
        github_url=github_url,
        linkedin_url=linkedin_url,
        phone_display=phone_display,
        phone_url=phone_url,
        contact_email=contact_email
    )

    greeting_block = f"{greeting_text}\n\n" if greeting_text else ""
    plain = (
        f"{greeting_block}"
        f"{message_body}\n\n"
        f"--\n"
        f"Md. Taher Bin Omar Hijbullah\n"
        f"Python / Django Developer • AI/ML Enthusiast • Research Enthusiast\n"
        f"Website: https://hijbullah.me\n"
        f"Email: {contact_email}\n"
        f"GitHub: {github_url}\n"
        f"LinkedIn: {linkedin_url}"
        f"{phone_plain}\n"
    )

    return _send_clean_email(
        subject=subject,
        text_content=plain,
        html_content=html,
        to_email=to_email,
        reply_to=contact_email,
        from_email=contact_email,
        is_direct_mail=True,
        attachments=attachments,
    )



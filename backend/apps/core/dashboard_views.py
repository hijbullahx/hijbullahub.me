import json
import datetime
from collections import Counter
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.http import JsonResponse
from django.contrib.auth import authenticate, login as auth_login, logout as auth_logout
from django.contrib.auth.decorators import login_required, user_passes_test
from django.views.decorators.http import require_POST
from django.contrib import messages
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.db.models import Count

from apps.core.models import (
    EmailTemplate,
    Highlight,
    HomeSection,
    InquiryType,
    NavItem,
    NewsItem,
    PageContent,
    PageVisit,
    SiteText,
)
from apps.core.site_content import reset_group_to_defaults
from apps.hero.models import Hero
from apps.about.models import About
from apps.skills.models import Skill
from apps.education.models import Education
from apps.experience.models import Experience
from apps.achievements.models import Achievement
from apps.contact.models import Contact, ContactProfile, Feedback
from apps.projects.models import Project, ProjectImage, Tag, ProjectAcquisition
from apps.ai_lab.models import AILab
from apps.research.models import Research
from apps.hire.models import HireRequest
from apps.site_settings.models import SiteSetting
from apps.core.email_utils import send_proposal_custom_reply, send_contact_custom_reply, send_direct_custom_email, get_contact_email
from apps.core.throttle import clear_login_failures, is_login_locked, record_login_failure
from apps.core.dashboard_forms import (
    AboutForm,
    AchievementForm,
    AILabForm,
    AppearanceForm,
    ContactProfileForm,
    EducationForm,
    EmailSettingsForm,
    EmailTemplateForm,
    ExperienceForm,
    FeedbackForm,
    HeroForm,
    HighlightForm,
    HomeSectionForm,
    InquiryTypeForm,
    NavItemForm,
    NewsItemForm,
    PageContentForm,
    ProjectForm,
    ProjectImageForm,
    ResearchForm,
    SiteSettingForm,
    SiteTextForm,
    SkillForm,
)


def _flash_form_errors(request, form):
    for field, errs in form.errors.items():
        label = "" if field == "__all__" else f"{field.replace('_', ' ').capitalize()}: "
        for err in errs:
            messages.error(request, f"{label}{err}")


def _dash_redirect(request, fallback="dashboard"):
    next_url = (request.POST.get("next") or "").strip()
    if next_url and url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(next_url)
    return redirect(fallback)


def _dash_base_context(active_section):
    return {
        "active_section": active_section,
        "unread_contacts_count": Contact.objects.filter(is_read=False).count(),
    }


def dashboard_login_view(request):
    next_url = request.POST.get("next") or request.GET.get("next") or ""

    if request.user.is_authenticated and request.user.is_staff:
        if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
            return redirect(next_url)
        return redirect("dashboard")

    error_message = None
    if request.method == "POST":
        u = request.POST.get("username", "").strip()
        p = request.POST.get("password", "")
        if is_login_locked(request, u, limit=5, window_seconds=900):
            error_message = "Too many failed login attempts. Please wait 15 minutes and try again."
        else:
            user = authenticate(request, username=u, password=p)
            if user is not None and user.is_staff:
                clear_login_failures(request, u)
                auth_login(request, user)
                messages.success(request, f"Signed in as {user.username}.")
                if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
                    return redirect(next_url)
                return redirect("dashboard")
            else:
                record_login_failure(request, u, window_seconds=900)
                error_message = "Invalid username or password, or account does not have staff access."

    return render(request, "dashboard/login.html", {"error_message": error_message, "next": next_url})


@require_POST
def dashboard_logout_view(request):
    auth_logout(request)
    messages.success(request, "Signed out.")
    return redirect("dashboard_login")


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_send_monthly_report_view(request):
    """Admin endpoint to dispatch live 30-day analytics report email on demand."""
    if not request.user.is_staff:
        return JsonResponse({"status": "error", "message": "Staff access required."}, status=403)

    try:
        from apps.core.email_utils import send_monthly_analytics_report_email
        success = send_monthly_analytics_report_email()
        if success:
            return JsonResponse({"status": "success", "message": f"Monthly analytics report dispatched to {get_contact_email()}."})
        else:
            return JsonResponse({"status": "error", "message": "Failed to dispatch email. Please verify SMTP host and credentials."}, status=500)
    except Exception as e:
        return JsonResponse({"status": "error", "message": f"SMTP Error: {str(e)}"}, status=500)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
def dashboard_view(request):
    """Lightweight Dashboard Overview (page views, unique visitors, unread messages, quick links)."""
    now = timezone.localtime(timezone.now())
    today = now.date()
    start_of_today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    start_of_tomorrow = start_of_today + datetime.timedelta(days=1)
    start_30 = start_of_today - datetime.timedelta(days=29)

    total_page_views = PageVisit.objects.count()
    today_page_views = PageVisit.objects.filter(
        timestamp__gte=start_of_today,
        timestamp__lt=start_of_tomorrow,
    ).count()
    qs_30 = PageVisit.objects.filter(timestamp__gte=start_30)
    last_30_days = qs_30.count()
    unique_visitors_30d = qs_30.exclude(ip_address="").values("ip_address").distinct().count()

    all_visit_dates = Counter(
        timezone.localtime(ts).date()
        for ts in PageVisit.objects.values_list("timestamp", flat=True)
        if ts is not None
    )
    if all_visit_dates:
        peak_date, peak_day_count = max(
            all_visit_dates.items(),
            key=lambda item: (item[1], item[0]),
        )
        peak_day_formatted = peak_date.strftime("%d %b %Y")
    else:
        peak_day_formatted = "No data yet"
        peak_day_count = 0

    top_pages = list(
        PageVisit.objects.values("page").annotate(count=Count("id")).order_by("-count")[:6]
    )

    raw_locations = list(
        PageVisit.objects.exclude(country="")
        .values("country", "city")
        .annotate(count=Count("id"))
        .order_by("-count")[:8]
    )
    loc_denom = total_page_views or 1
    top_locations = [
        {
            "label": f"{row['city']}, {row['country']}" if row.get("city") else row["country"],
            "country": row["country"],
            "city": row.get("city") or "",
            "count": row["count"],
            "percent": max(4, int((row["count"] / loc_denom) * 100)),
        }
        for row in raw_locations
    ]

    top_referrers = list(
        PageVisit.objects.exclude(referrer="")
        .values("referrer")
        .annotate(count=Count("id"))
        .order_by("-count")[:6]
    )

    days_14_ago = today - datetime.timedelta(days=13)
    daily_map = {d: c for d, c in all_visit_dates.items() if d >= days_14_ago}
    max_daily = max(daily_map.values(), default=1) or 1
    daily_trend = []
    for i in range(14):
        d = days_14_ago + datetime.timedelta(days=i)
        c = daily_map.get(d, 0)
        daily_trend.append({
            "date_str": d.strftime("%d %b"),
            "count": c,
            "height_percent": max(8, int((c / max_daily) * 100)) if c > 0 else 4,
        })

    context = {
        **_dash_base_context("overview"),
        "projects_count": Project.objects.count(),
        "contacts_count": Contact.objects.count(),
        "research_count": Research.objects.count(),
        "ai_count": AILab.objects.count(),
        "analytics": {
            "total_page_views": total_page_views,
            "today_page_views": today_page_views,
            "last_30_days": last_30_days,
            "unique_visitors_30d": unique_visitors_30d,
            "peak_day_formatted": peak_day_formatted,
            "peak_day_count": peak_day_count,
            "top_pages": top_pages,
            "top_locations": top_locations,
            "top_referrers": top_referrers,
            "daily_trend": daily_trend,
        },
    }
    return render(request, "dashboard/overview.html", context)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
def dashboard_messages_view(request):
    from django.db.models import Q

    q = (request.GET.get("q") or "").strip()
    unread_only = request.GET.get("unread") == "1"
    active_tab = (request.GET.get("tab") or "inbox").strip().lower()
    if active_tab not in ("inbox", "sent", "mailbox", "compose"):
        active_tab = "inbox"

    base_inbox = Contact.objects.exclude(subject__startswith="[Outbound]").order_by("-timestamp")
    base_sent = Contact.objects.filter(
        Q(subject__startswith="[Outbound]") | ~Q(admin_reply="")
    ).order_by("-replied_at", "-timestamp")

    inbox_qs = base_inbox
    if unread_only:
        inbox_qs = inbox_qs.filter(is_read=False)
    if q:
        inbox_qs = inbox_qs.filter(
            Q(name__icontains=q)
            | Q(email__icontains=q)
            | Q(subject__icontains=q)
            | Q(message__icontains=q)
        )

    sent_qs = base_sent
    if q:
        sent_qs = sent_qs.filter(
            Q(name__icontains=q)
            | Q(email__icontains=q)
            | Q(subject__icontains=q)
            | Q(message__icontains=q)
            | Q(admin_reply__icontains=q)
        )

    context = {
        **_dash_base_context("messages"),
        "active_tab": active_tab,
        "contacts": inbox_qs,
        "sent_messages": sent_qs,
        "inbox_count": base_inbox.count(),
        "sent_count": base_sent.count(),
        "hire_requests": HireRequest.objects.all().order_by("-created_at"),
        "search_query": q,
        "unread_only": unread_only,
    }
    return render(request, "dashboard/messages.html", context)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_toggle_contact_read_view(request, contact_id):
    contact = get_object_or_404(Contact, id=contact_id)
    contact.is_read = not contact.is_read
    contact.save(update_fields=["is_read"])
    status_label = "read" if contact.is_read else "unread"
    messages.success(request, f"Marked message from '{contact.name}' as {status_label}.")
    return _dash_redirect(request, fallback="dashboard_messages")


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
def dashboard_profile_view(request):
    context = {
        **_dash_base_context("profile"),
        "hero": Hero.objects.filter(is_active=True).first(),
        "about": About.objects.first(),
        "site_setting": SiteSetting.objects.first(),
        "news_items": NewsItem.objects.all().order_by("-date", "-id"),
    }
    return render(request, "dashboard/profile.html", context)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_add_news_view(request):
    form = NewsItemForm(request.POST)
    if form.is_valid():
        item = form.save()
        messages.success(request, f"Update '{item.text[:40]}' added.")
    else:
        _flash_form_errors(request, form)
    return _dash_redirect(request, fallback="dashboard_profile")


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_edit_news_view(request, news_id):
    item = get_object_or_404(NewsItem, id=news_id)
    form = NewsItemForm(request.POST, instance=item)
    if form.is_valid():
        form.save()
        messages.success(request, "Update saved.")
    else:
        _flash_form_errors(request, form)
    return _dash_redirect(request, fallback="dashboard_achievements")


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_delete_news_view(request, news_id):
    item = get_object_or_404(NewsItem, id=news_id)
    item.delete()
    messages.success(request, "Update deleted.")
    return _dash_redirect(request, fallback="dashboard_profile")


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
def dashboard_projects_view(request):
    context = {
        **_dash_base_context("projects"),
        "projects": Project.objects.all().prefetch_related("tech_stack", "images").order_by("display_order", "-created_at"),
    }
    return render(request, "dashboard/projects.html", context)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
def dashboard_research_view(request):
    context = {
        **_dash_base_context("research"),
        "research_list": Research.objects.all().order_by("-year", "-created_at"),
    }
    return render(request, "dashboard/research.html", context)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
def dashboard_experiments_view(request):
    context = {
        **_dash_base_context("experiments"),
        "ai_list": AILab.objects.all().order_by("-created_at"),
    }
    return render(request, "dashboard/experiments.html", context)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
def dashboard_experience_view(request):
    context = {
        **_dash_base_context("experience"),
        "experience_list": Experience.objects.all().order_by("-start_date", "display_order", "-created_at"),
        "education_list": Education.objects.all().order_by("display_order", "-end_date"),
    }
    return render(request, "dashboard/experience.html", context)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
def dashboard_skills_view(request):
    context = {
        **_dash_base_context("skills"),
        "skills": Skill.objects.all().order_by("display_order", "category", "name"),
    }
    return render(request, "dashboard/skills.html", context)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
def dashboard_achievements_view(request):
    context = {
        **_dash_base_context("achievements"),
        "news_items": NewsItem.objects.all().order_by("-date", "-id"),
        "achievements": Achievement.objects.all().order_by("-date", "-created_at"),
    }
    return render(request, "dashboard/achievements.html", context)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
def dashboard_testimonials_view(request):
    context = {
        **_dash_base_context("testimonials"),
        "feedbacks": Feedback.objects.all().order_by("display_order", "-created_at"),
        "endorse_url": request.build_absolute_uri(reverse("endorse")),
    }
    return render(request, "dashboard/testimonials.html", context)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
def dashboard_channels_view(request):
    context = {
        **_dash_base_context("channels"),
        "contact_profiles": ContactProfile.objects.all().order_by("display_order", "id"),
    }
    return render(request, "dashboard/channels.html", context)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
def dashboard_pages_view(request):
    context = {
        **_dash_base_context("pages"),
        "page_contents": PageContent.objects.all().order_by("key"),
        "home_sections": HomeSection.objects.all().order_by("display_order", "id"),
        "highlights": Highlight.objects.all().order_by("display_order", "id"),
        "inquiry_types": InquiryType.objects.all().order_by("display_order", "id"),
        "site_texts": SiteText.objects.all().order_by("key"),
    }
    return render(request, "dashboard/pages.html", context)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
def dashboard_appearance_view(request):
    context = {
        **_dash_base_context("appearance"),
        "site_setting": SiteSetting.objects.first(),
        "nav_items": NavItem.objects.all().order_by("display_order", "id"),
    }
    return render(request, "dashboard/appearance.html", context)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
def dashboard_emails_view(request):
    context = {
        **_dash_base_context("emails"),
        "site_setting": SiteSetting.objects.first(),
        "email_templates": EmailTemplate.objects.all().order_by("key"),
    }
    return render(request, "dashboard/emails.html", context)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_update_hero_view(request):
    hero = Hero.objects.filter(is_active=True).first()
    if not hero:
        hero = Hero(name="Md. Taher Bin Omar Hijbullah", is_active=True)

    form = HeroForm(request.POST, request.FILES, instance=hero)
    if form.is_valid():
        form.save()
        messages.success(request, "Hero section updated successfully.")
    else:
        _flash_form_errors(request, form)
    return _dash_redirect(request)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_update_about_view(request):
    about = About.objects.first() or About()
    form = AboutForm(request.POST, request.FILES, instance=about)
    if form.is_valid():
        form.save()
        messages.success(request, "About information updated successfully.")
    else:
        _flash_form_errors(request, form)
    return _dash_redirect(request)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_add_skill_view(request):
    form = SkillForm(request.POST, request.FILES)
    if form.is_valid():
        skill = form.save()
        messages.success(request, f"Skill '{skill.name}' added successfully.")
    else:
        _flash_form_errors(request, form)
    return _dash_redirect(request)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_delete_skill_view(request, skill_id):
    skill = get_object_or_404(Skill, id=skill_id)
    name = skill.name
    skill.delete()
    messages.success(request, f"Skill '{name}' deleted.")
    return _dash_redirect(request)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_add_project_view(request):
    form = ProjectForm(request.POST, request.FILES)
    if form.is_valid():
        project = form.save()
        messages.success(request, f"Project '{project.title}' added.")
    else:
        _flash_form_errors(request, form)
    return _dash_redirect(request)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_delete_project_view(request, project_id):
    project = get_object_or_404(Project, id=project_id)
    title = project.title
    project.delete()
    messages.success(request, f"Project '{title}' removed.")
    return _dash_redirect(request)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_add_education_view(request):
    form = EducationForm(request.POST, request.FILES)
    if form.is_valid():
        edu = form.save(commit=False)
        edu.is_active = True
        edu.save()
        messages.success(request, f"Academic credential '{edu.degree_name}' added.")
    else:
        _flash_form_errors(request, form)
    return _dash_redirect(request)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_delete_education_view(request, education_id):
    edu = get_object_or_404(Education, id=education_id)
    name = edu.degree_name
    edu.delete()
    messages.success(request, f"Academic credential '{name}' removed.")
    return _dash_redirect(request)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_add_experience_view(request):
    form = ExperienceForm(request.POST, request.FILES)
    if form.is_valid():
        exp = form.save()
        messages.success(request, f"Work experience '{exp.role}' added.")
    else:
        _flash_form_errors(request, form)
    return _dash_redirect(request)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_delete_experience_view(request, experience_id):
    exp = get_object_or_404(Experience, id=experience_id)
    role = exp.role
    exp.delete()
    messages.success(request, f"Work experience '{role}' removed.")
    return _dash_redirect(request)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_add_ai_lab_view(request):
    form = AILabForm(request.POST, request.FILES)
    if form.is_valid():
        item = form.save()
        messages.success(request, f"AI/ML experiment '{item.title}' registered.")
    else:
        _flash_form_errors(request, form)
    return _dash_redirect(request)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_edit_ai_lab_view(request, ai_id):
    item = get_object_or_404(AILab, id=ai_id)
    form = AILabForm(request.POST, request.FILES, instance=item)
    if form.is_valid():
        item = form.save()
        messages.success(request, f"AI/ML experiment '{item.title}' updated.")
    else:
        _flash_form_errors(request, form)
    return _dash_redirect(request)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_delete_ai_lab_view(request, ai_id):
    item = get_object_or_404(AILab, id=ai_id)
    title = item.title
    item.delete()
    messages.success(request, f"AI/ML experiment '{title}' removed.")
    return _dash_redirect(request)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_add_research_view(request):
    form = ResearchForm(request.POST, request.FILES)
    if form.is_valid():
        item = form.save()
        messages.success(request, f"Research paper '{item.title}' registered.")
    else:
        _flash_form_errors(request, form)
    return _dash_redirect(request)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_edit_research_view(request, research_id):
    item = get_object_or_404(Research, id=research_id)
    form = ResearchForm(request.POST, request.FILES, instance=item)
    if form.is_valid():
        item = form.save()
        messages.success(request, f"Research publication '{item.title}' updated.")
    else:
        _flash_form_errors(request, form)
    return _dash_redirect(request)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_delete_research_view(request, research_id):
    item = get_object_or_404(Research, id=research_id)
    title = item.title
    item.delete()
    messages.success(request, f"Research publication '{title}' removed.")
    return _dash_redirect(request)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_add_achievement_view(request):
    form = AchievementForm(request.POST, request.FILES)
    if form.is_valid():
        ach = form.save()
        messages.success(request, f"Achievement '{ach.title}' added.")
    else:
        _flash_form_errors(request, form)
    return _dash_redirect(request)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_edit_achievement_view(request, achievement_id):
    ach = get_object_or_404(Achievement, id=achievement_id)
    form = AchievementForm(request.POST, request.FILES, instance=ach)
    if form.is_valid():
        ach = form.save(commit=False)
        if request.POST.get("clear_certificate_file") == "on" and "certificate_file" not in request.FILES:
            ach.certificate_file = None
        ach.save()
        messages.success(request, f"Achievement '{ach.title}' updated.")
    else:
        _flash_form_errors(request, form)
    return _dash_redirect(request)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_delete_achievement_view(request, achievement_id):
    ach = get_object_or_404(Achievement, id=achievement_id)
    title = ach.title
    ach.delete()
    messages.success(request, f"Achievement '{title}' removed.")
    return _dash_redirect(request)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_delete_contact_view(request, contact_id):
    contact = get_object_or_404(Contact, id=contact_id)
    contact.delete()
    messages.success(request, "Message deleted.")
    return _dash_redirect(request)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_update_settings_view(request):
    setting = SiteSetting.objects.first() or SiteSetting()
    form = SiteSettingForm(request.POST, request.FILES, instance=setting)
    if form.is_valid():
        form.save()
        messages.success(request, "Site identity and configuration updated.")
    else:
        _flash_form_errors(request, form)
    return _dash_redirect(request)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_update_appearance_view(request):
    setting = SiteSetting.objects.first() or SiteSetting()
    form = AppearanceForm(request.POST, request.FILES, instance=setting)
    if form.is_valid():
        form.save()
        messages.success(request, "Appearance settings saved.")
    else:
        _flash_form_errors(request, form)
    return _dash_redirect(request, fallback="dashboard_appearance")


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_update_email_settings_view(request):
    setting = SiteSetting.objects.first() or SiteSetting()
    form = EmailSettingsForm(request.POST, instance=setting)
    if form.is_valid():
        form.save()
        messages.success(request, "Email notification settings saved.")
    else:
        _flash_form_errors(request, form)
    return _dash_redirect(request, fallback="dashboard_emails")


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_edit_page_content_view(request, page_id):
    page = get_object_or_404(PageContent, id=page_id)
    form = PageContentForm(request.POST, request.FILES, instance=page)
    if form.is_valid():
        form.save()
        messages.success(request, f"{page.get_key_display()} page updated.")
    else:
        _flash_form_errors(request, form)
    return _dash_redirect(request, fallback="dashboard_pages")


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_edit_home_section_view(request, section_id):
    section = get_object_or_404(HomeSection, id=section_id)
    form = HomeSectionForm(request.POST, instance=section)
    if form.is_valid():
        form.save()
        messages.success(request, f"Home section '{section.get_key_display()}' updated.")
    else:
        _flash_form_errors(request, form)
    return _dash_redirect(request, fallback="dashboard_pages")


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_edit_nav_item_view(request, nav_id):
    nav = get_object_or_404(NavItem, id=nav_id)
    form = NavItemForm(request.POST, instance=nav)
    if form.is_valid():
        form.save()
        messages.success(request, f"Navigation item '{nav.label}' updated.")
    else:
        _flash_form_errors(request, form)
    return _dash_redirect(request, fallback="dashboard_appearance")


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_edit_highlight_view(request, highlight_id):
    item = get_object_or_404(Highlight, id=highlight_id)
    form = HighlightForm(request.POST, instance=item)
    if form.is_valid():
        form.save()
        messages.success(request, f"Highlight '{item.label}' updated.")
    else:
        _flash_form_errors(request, form)
    return _dash_redirect(request, fallback="dashboard_pages")


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_edit_inquiry_type_view(request, type_id):
    item = get_object_or_404(InquiryType, id=type_id)
    form = InquiryTypeForm(request.POST, instance=item)
    if form.is_valid():
        form.save()
        messages.success(request, f"Inquiry type '{item.label}' updated.")
    else:
        _flash_form_errors(request, form)
    return _dash_redirect(request, fallback="dashboard_pages")


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_edit_email_template_view(request, template_id):
    tpl = get_object_or_404(EmailTemplate, id=template_id)
    form = EmailTemplateForm(request.POST, instance=tpl)
    if form.is_valid():
        form.save()
        messages.success(request, f"Email template '{tpl.key}' updated.")
    else:
        _flash_form_errors(request, form)
    return _dash_redirect(request, fallback="dashboard_emails")


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_edit_site_text_view(request, text_id):
    st = get_object_or_404(SiteText, id=text_id)
    form = SiteTextForm(request.POST, instance=st)
    if form.is_valid():
        form.save()
        messages.success(request, f"Label '{st.key}' updated.")
    else:
        _flash_form_errors(request, form)
    return _dash_redirect(request, fallback="dashboard_pages")


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_reset_defaults_view(request, group_name):
    try:
        reset_group_to_defaults(group_name)
        messages.success(request, f"Reset '{group_name}' to defaults.")
    except ValueError as err:
        messages.error(request, str(err))
    return _dash_redirect(request)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_add_project_image_view(request, project_id):
    project = get_object_or_404(Project, id=project_id)
    form = ProjectImageForm(request.POST, request.FILES)
    if form.is_valid():
        img = form.save(commit=False)
        img.project = project
        img.save()
        messages.success(request, f"Screenshot added to '{project.title}'.")
    else:
        _flash_form_errors(request, form)
    return _dash_redirect(request, fallback="dashboard_projects")


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_delete_project_image_view(request, image_id):
    img = get_object_or_404(ProjectImage, id=image_id)
    img.delete()
    messages.success(request, "Screenshot removed.")
    return _dash_redirect(request, fallback="dashboard_projects")


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_toggle_feedback_view(request, feedback_id):
    try:
        feedback = get_object_or_404(Feedback, id=feedback_id)
        feedback.is_visible = not feedback.is_visible
        feedback.save()
        status_text = "visible on public site" if feedback.is_visible else "hidden from public view"
        messages.success(request, f"Review from '{feedback.name}' is now {status_text}.")
    except Exception as e:
        messages.error(request, f"Failed to update review visibility: {str(e)}")
    return _dash_redirect(request)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_add_feedback_view(request):
    form = FeedbackForm(request.POST, request.FILES)
    if form.is_valid():
        fb = form.save()
        messages.success(request, f"Endorsement from '{fb.name}' added.")
    else:
        _flash_form_errors(request, form)
    return _dash_redirect(request, fallback="dashboard_testimonials")


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_edit_feedback_view(request, feedback_id):
    fb = get_object_or_404(Feedback, id=feedback_id)
    form = FeedbackForm(request.POST, request.FILES, instance=fb)
    if form.is_valid():
        fb = form.save(commit=False)
        if request.POST.get("clear_document") == "on" and "document" not in request.FILES:
            fb.document = None
        fb.save()
        messages.success(request, f"Endorsement from '{fb.name}' updated.")
    else:
        _flash_form_errors(request, form)
    return _dash_redirect(request, fallback="dashboard_testimonials")


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_reply_feedback_view(request, feedback_id):
    try:
        feedback = get_object_or_404(Feedback, id=feedback_id)
        reply = request.POST.get("admin_reply", "").strip()
        display_order = request.POST.get("display_order", "0").strip()
        try:
            feedback.display_order = int(display_order)
        except ValueError:
            feedback.display_order = 0
        feedback.admin_reply = reply
        feedback.save()
        messages.success(request, f"Reply and display order saved for review by '{feedback.name}'.")
    except Exception as e:
        messages.error(request, f"Failed to save reply: {str(e)}")
    return _dash_redirect(request)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_delete_feedback_view(request, feedback_id):
    try:
        feedback = get_object_or_404(Feedback, id=feedback_id)
        name = feedback.name
        feedback.delete()
        messages.success(request, f"Review from '{name}' permanently deleted.")
    except Exception as e:
        messages.error(request, f"Failed to delete review: {str(e)}")
    return _dash_redirect(request)


# ── Drag-and-Drop Reorder API ──────────────────────────────────────────────────
@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_reorder_view(request, item_type):
    if not request.user.is_staff:
        return JsonResponse({"status": "error", "message": "Staff access required."}, status=403)

    try:
        data = json.loads(request.body)
        order_ids = data.get("order", [])
        if not isinstance(order_ids, list):
            return JsonResponse({"status": "error", "message": "Invalid ordering payload."}, status=400)

        model_map = {
            "skills": Skill,
            "projects": Project,
            "education": Education,
            "experience": Experience,
            "channels": ContactProfile,
            "home_sections": HomeSection,
            "nav_items": NavItem,
        }

        model = model_map.get(item_type)
        if not model:
            return JsonResponse({"status": "error", "message": f"Unsupported reorder type '{item_type}'."}, status=400)

        for index, item_id in enumerate(order_ids):
            model.objects.filter(id=item_id).update(display_order=index)

        if item_type in ("home_sections", "nav_items", "channels"):
            from apps.core.site_content import invalidate_site_content_cache
            invalidate_site_content_cache()

        return JsonResponse({"status": "success", "message": f"{item_type.capitalize()} order updated."})
    except Exception as e:
        return JsonResponse({"status": "error", "message": str(e)}, status=500)


# ── Item Edit Handlers ─────────────────────────────────────────────────────────
@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_edit_skill_view(request, skill_id):
    skill = get_object_or_404(Skill, id=skill_id)
    form = SkillForm(request.POST, request.FILES, instance=skill)
    if form.is_valid():
        skill = form.save()
        messages.success(request, f"Skill '{skill.name}' updated.")
    else:
        _flash_form_errors(request, form)
    return _dash_redirect(request)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_edit_project_view(request, project_id):
    project = get_object_or_404(Project, id=project_id)
    form = ProjectForm(request.POST, request.FILES, instance=project)
    if form.is_valid():
        project = form.save()
        messages.success(request, f"Project '{project.title}' updated.")
    else:
        _flash_form_errors(request, form)
    return _dash_redirect(request)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_edit_education_view(request, education_id):
    edu = get_object_or_404(Education, id=education_id)
    form = EducationForm(request.POST, request.FILES, instance=edu)
    if form.is_valid():
        edu = form.save()
        messages.success(request, f"Academic credential '{edu.degree_name}' updated.")
    else:
        _flash_form_errors(request, form)
    return _dash_redirect(request)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_edit_experience_view(request, experience_id):
    exp = get_object_or_404(Experience, id=experience_id)
    form = ExperienceForm(request.POST, request.FILES, instance=exp)
    if form.is_valid():
        exp = form.save()
        messages.success(request, f"Work experience '{exp.role}' updated.")
    else:
        _flash_form_errors(request, form)
    return _dash_redirect(request)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_reply_hire_view(request, hire_id):
    if not request.user.is_staff:
        messages.error(request, "Staff access required.")
        return _dash_redirect(request)

    hire = get_object_or_404(HireRequest, id=hire_id)
    summary = " ".join((hire.work_details or "").split())[:60]
    default_subject = f"Re: Your project inquiry - {summary}" if summary else "Re: Your project inquiry"
    subject = request.POST.get("subject", "").strip() or default_subject
    message = request.POST.get("message", "").strip()
    status_choice = request.POST.get("status", "").strip()

    if not message:
        messages.error(request, "Reply message body cannot be empty.")
        return _dash_redirect(request)

    rate_info = hire.formatted_rate
    sent = send_proposal_custom_reply(
        name=hire.name,
        to_email=hire.email,
        subject=subject,
        reply_message=message,
        work_details=hire.work_details,
        rate_info=rate_info,
        duration=hire.duration
    )

    hire.admin_reply = message
    hire.replied_at = timezone.now()
    if status_choice in ["new", "reviewed", "accepted", "rejected"]:
        hire.status = status_choice
    elif hire.status == "new":
        hire.status = "reviewed"
    hire.is_read = True
    hire.save()

    if sent:
        messages.success(request, f"Reply dispatched directly to {hire.name} <{hire.email}> from system email.")
    else:
        messages.warning(request, f"Reply saved in database, but system email dispatch encountered an issue. Check SMTP logs.")

    return _dash_redirect(request)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_delete_hire_view(request, hire_id):
    if not request.user.is_staff:
        messages.error(request, "Staff access required.")
        return _dash_redirect(request)

    hire = get_object_or_404(HireRequest, id=hire_id)
    client_name = hire.name
    hire.delete()
    messages.success(request, f"Hire proposal from '{client_name}' permanently deleted.")
    return _dash_redirect(request)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_reply_contact_view(request, contact_id):
    if not request.user.is_staff:
        messages.error(request, "Staff access required.")
        return _dash_redirect(request)

    contact = get_object_or_404(Contact, id=contact_id)
    subject = request.POST.get("subject", "").strip() or f"Re: {contact.subject}"
    message = request.POST.get("message", "").strip()

    if not message:
        messages.error(request, "Reply message body cannot be empty.")
        return _dash_redirect(request)

    sent = send_contact_custom_reply(
        name=contact.name,
        to_email=contact.email,
        subject=subject,
        reply_message=message,
        original_subject=contact.subject,
        original_message=contact.message
    )

    contact.admin_reply = message
    contact.replied_at = timezone.now()
    contact.is_read = True
    contact.save()

    if sent:
        messages.success(request, f"Reply dispatched directly to {contact.name} <{contact.email}> from system email.")
    else:
        messages.warning(request, f"Reply saved, but system email dispatch encountered an issue. Check SMTP logs.")

    return _dash_redirect(request)


# ── Professional Channels (ContactProfile) Handlers ───────────────────────────
@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_add_contact_profile_view(request):
    form = ContactProfileForm(request.POST, request.FILES)
    if form.is_valid():
        profile = form.save()
        messages.success(request, f"Professional channel '{profile.title}' added successfully.")
    else:
        _flash_form_errors(request, form)
    return _dash_redirect(request)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_edit_contact_profile_view(request, profile_id):
    profile = get_object_or_404(ContactProfile, id=profile_id)
    form = ContactProfileForm(request.POST, request.FILES, instance=profile)
    if form.is_valid():
        profile = form.save()
        messages.success(request, f"Professional channel '{profile.title}' updated successfully.")
    else:
        _flash_form_errors(request, form)
    return _dash_redirect(request)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_delete_contact_profile_view(request, profile_id):
    profile = get_object_or_404(ContactProfile, id=profile_id)
    title = profile.title
    profile.delete()
    try:
        from apps.contact.models import get_active_primary_email
        setting = SiteSetting.objects.first()
        if setting:
            setting.email = get_active_primary_email()
            setting.save(update_fields=["email"])
    except Exception:
        pass
    messages.success(request, f"Professional channel '{title}' deleted successfully.")
    return _dash_redirect(request)


# ── Direct Outbound Email System ──────────────────────────────────────────────
@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_send_direct_mail_view(request):
    """
    Dispatches a direct email to any recipient from the integrated email (info@hijbullah.me),
    auto-attaching the owner's profile links (GitHub, LinkedIn, WhatsApp/Phone, Portfolio),
    with optional multi-file attachments (PDF, Docs, Images, ZIP up to 25MB total).
    """
    if not request.user.is_staff:
        messages.error(request, "Staff access required.")
        return _dash_redirect(request)

    to_email = request.POST.get("to_email", "").strip()
    recipient_name = request.POST.get("recipient_name", "").strip()
    subject = request.POST.get("subject", "").strip()
    message = request.POST.get("message", "").strip()

    if not to_email or not subject or not message:
        messages.error(request, "Recipient email, subject, and message are required.")
        return _dash_redirect(request)

    if "@" not in to_email or "." not in to_email:
        messages.error(request, f"'{to_email}' is not a valid email address.")
        return _dash_redirect(request)

    # Process and validate attachments
    attachments = request.FILES.getlist("attachments")
    MAX_TOTAL_SIZE = 25 * 1024 * 1024  # 25 MB
    total_attachment_size = sum(f.size for f in attachments) if attachments else 0

    if total_attachment_size > MAX_TOTAL_SIZE:
        messages.error(request, "Total file attachment size exceeds 25MB limit. Please attach smaller files.")
        return _dash_redirect(request)

    sent = send_direct_custom_email(
        to_email=to_email,
        subject=subject,
        message_body=message,
        recipient_name=recipient_name,
        attachments=attachments,
    )

    sender_email = get_contact_email()

    if sent:
        att_note = f" (with {len(attachments)} attached file{'s' if len(attachments) != 1 else ''})" if attachments else ""
        try:
            att_names = ", ".join([f.name for f in attachments]) if attachments else "None"
            Contact.objects.create(
                name=recipient_name or to_email,
                email=to_email,
                subject=f"[Outbound] {subject}",
                message=message,
                is_read=True,
                admin_reply=f"Dispatched via Direct Mail Console to {to_email}. Attachments: {att_names}",
                replied_at=timezone.now()
            )
        except Exception:
            pass

        dest_label = f"{recipient_name} <{to_email}>" if recipient_name else f"<{to_email}>"
        messages.success(
            request,
            f"Email successfully dispatched to {dest_label} from {sender_email} with your profile links auto-attached{att_note}."
        )
    else:
        from apps.core.email_utils import get_last_email_error
        err_msg = get_last_email_error()
        err_hint = f" [Details: {err_msg}]" if err_msg else ""
        messages.error(
            request,
            f"Failed to dispatch email to <{to_email}>{err_hint}. Please verify SMTP server settings."
        )

    return _dash_redirect(request)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
def dashboard_inbox_list_view(request):
    """
    JSON API for fetching latest messages from info@hijbullah.me via IMAP SSL.
    """
    from apps.core.imap_utils import fetch_inbox_messages
    try:
        limit = int(request.GET.get("limit", 25))
    except (TypeError, ValueError):
        limit = 25
    limit = max(1, min(limit, 50))
    search = request.GET.get("q", "").strip()
    data = fetch_inbox_messages(limit=limit, search_term=search)
    return JsonResponse(data)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
def dashboard_inbox_detail_view(request, uid):
    """
    JSON API for fetching full email body and attachment metadata by UID.
    """
    from apps.core.imap_utils import fetch_inbox_message_detail
    data = fetch_inbox_message_detail(str(uid))
    return JsonResponse(data)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
def dashboard_inbox_attachment_view(request, uid, att_idx):
    """
    Downloads an email attachment from IMAP with safe Content-Disposition encoding.
    """
    import io
    from apps.core.imap_utils import fetch_attachment_content
    from django.http import FileResponse, Http404

    filename, payload, content_type = fetch_attachment_content(str(uid), int(att_idx))
    if not payload:
        raise Http404("Attachment not found or expired.")

    safe_name = (filename or f"attachment_{att_idx}").replace("\r", "").replace("\n", "")
    return FileResponse(
        io.BytesIO(payload),
        as_attachment=True,
        filename=safe_name,
        content_type=content_type or "application/octet-stream",
    )


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_inbox_delete_view(request, uid):
    """
    Permanently deletes an email by UID from the server INBOX (cPanel Webmail).
    """
    from apps.core.imap_utils import delete_inbox_message
    res = delete_inbox_message(str(uid))
    return JsonResponse(res)





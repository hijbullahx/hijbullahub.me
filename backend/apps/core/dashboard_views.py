import json
import datetime
from collections import Counter
from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse
from django.contrib.auth import authenticate, login as auth_login, logout as auth_logout
from django.contrib.auth.decorators import login_required, user_passes_test
from django.views.decorators.http import require_POST
from django.contrib import messages
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.db.models import Count

from apps.core.models import PageVisit
from apps.hero.models import Hero
from apps.about.models import About
from apps.skills.models import Skill
from apps.education.models import Education
from apps.experience.models import Experience
from apps.achievements.models import Achievement
from apps.contact.models import Contact, ContactProfile, Feedback
from apps.projects.models import Project, Tag, ProjectAcquisition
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
    ContactProfileForm,
    EducationForm,
    ExperienceForm,
    HeroForm,
    ProjectForm,
    ResearchForm,
    SiteSettingForm,
    SkillForm,
)


def _flash_form_errors(request, form):
    for field, errs in form.errors.items():
        label = "" if field == "__all__" else f"{field.replace('_', ' ').capitalize()}: "
        for err in errs:
            messages.error(request, f"{label}{err}")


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
                messages.success(request, f"Welcome back, {user.username}! Control studio active.")
                if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
                    return redirect(next_url)
                return redirect("dashboard")
            else:
                record_login_failure(request, u, window_seconds=900)
                error_message = "Authentication rejected. Invalid credentials or insufficient admin clearance."

    return render(request, "dashboard/login.html", {"error_message": error_message, "next": next_url})


@require_POST
def dashboard_logout_view(request):
    auth_logout(request)
    messages.success(request, "Logged out from executive studio successfully.")
    return redirect("dashboard_login")


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_send_monthly_report_view(request):
    """Admin endpoint to dispatch live 30-day analytics report email on demand."""
    if not request.user.is_staff:
        return JsonResponse({"status": "error", "message": "Administrative clearance required."}, status=403)

    try:
        from apps.core.email_utils import send_monthly_analytics_report_email
        success = send_monthly_analytics_report_email()
        if success:
            return JsonResponse({"status": "success", "message": "Monthly telemetry report dispatched to info@hijbullah.me successfully!"})
        else:
            return JsonResponse({"status": "error", "message": "Failed to dispatch email. Please verify SMTP host and credentials."}, status=500)
    except Exception as e:
        return JsonResponse({"status": "error", "message": f"SMTP Error: {str(e)}"}, status=500)


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
def dashboard_view(request):
    if not request.user.is_staff:
        messages.error(request, "Administrative clearance required.")
        return redirect("dashboard_login")

    hero = Hero.objects.filter(is_active=True).first()
    about = About.objects.first()
    skills = Skill.objects.all().order_by("display_order", "name")
    projects = Project.objects.all().order_by("display_order", "-created_at")
    education_list = Education.objects.all().order_by("display_order", "-end_date")
    experience_list = Experience.objects.all().order_by("display_order", "-highlight", "-created_at")
    ai_list = AILab.objects.all().order_by("-created_at")
    research_list = Research.objects.all().order_by("-created_at")
    achievements = Achievement.objects.all().order_by("-date", "-created_at")
    contacts = Contact.objects.all().order_by("-timestamp")
    hire_requests = HireRequest.objects.all().order_by("-created_at")
    feedbacks = Feedback.objects.all().order_by("-created_at")
    site_setting = SiteSetting.objects.first()
    contact_profiles = ContactProfile.objects.all().order_by("display_order", "id")

    # ── Analytics Telemetry Aggregation (Privacy-safe, MySQL timezone-table safe) ──
    now = timezone.localtime(timezone.now())
    today = now.date()
    start_of_today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    start_of_tomorrow = start_of_today + datetime.timedelta(days=1)

    total_clicks = PageVisit.objects.count()
    today_clicks = PageVisit.objects.filter(
        timestamp__gte=start_of_today,
        timestamp__lt=start_of_tomorrow,
    ).count()
    last_week_clicks = PageVisit.objects.filter(timestamp__gte=now - datetime.timedelta(days=7)).count()
    last_year_clicks = PageVisit.objects.filter(timestamp__gte=now - datetime.timedelta(days=365)).count()

    # Aggregate daily counts in Python using localtime() so cPanel MySQL without
    # loaded timezone tables never returns NULL from CONVERT_TZ / TruncDate.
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

    # Top location (Derived strictly from IP/headers - never requests browser GPS permission)
    top_loc_row = (
        PageVisit.objects
        .exclude(country__in=["", "Unknown", None])
        .values("country")
        .annotate(count=Count("id"))
        .order_by("-count")
        .first()
    )
    if top_loc_row:
        top_location = top_loc_row["country"]
        top_location_count = top_loc_row["count"]
    else:
        first_loc = PageVisit.objects.values("country").annotate(count=Count("id")).order_by("-count").first()
        top_location = "Local / Direct" if (first_loc and first_loc["country"] in ["Unknown", "Local / Direct", ""]) else (first_loc["country"] if first_loc else "Direct / Unspecified")
        top_location_count = first_loc["count"] if first_loc else 0

    # Top locations breakdown
    top_locations_list = list(
        PageVisit.objects
        .values("country")
        .annotate(count=Count("id"))
        .order_by("-count")[:5]
    )
    for loc in top_locations_list:
        if loc["country"] in ["", "Unknown"]:
            loc["country_display"] = "Local / Direct"
        else:
            loc["country_display"] = loc["country"]
        loc["percentage"] = round((loc["count"] / total_clicks * 100), 1) if total_clicks > 0 else 0

    # Top pages visited
    top_pages = list(
        PageVisit.objects
        .values("page")
        .annotate(count=Count("id"))
        .order_by("-count")[:6]
    )

    # 14-day daily chart data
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
            "height_percent": max(8, int((c / max_daily) * 100)) if c > 0 else 4
        })

    analytics = {
        "total_clicks": total_clicks,
        "today_clicks": today_clicks,
        "last_week_clicks": last_week_clicks,
        "last_year_clicks": last_year_clicks,
        "peak_day_formatted": peak_day_formatted,
        "peak_day_count": peak_day_count,
        "top_location": top_location,
        "top_location_count": top_location_count,
        "top_locations_list": top_locations_list,
        "top_pages": top_pages,
        "daily_trend": daily_trend,
    }

    context = {
        "hero": hero,
        "about": about,
        "skills": skills,
        "projects": projects,
        "education_list": education_list,
        "experience_list": experience_list,
        "ai_list": ai_list,
        "research_list": research_list,
        "achievements": achievements,
        "contacts": contacts,
        "hire_requests": hire_requests,
        "feedbacks": feedbacks,
        "site_setting": site_setting,
        "contact_profiles": contact_profiles,
        "projects_count": projects.count(),
        "contacts_count": contacts.count(),
        "unread_contacts_count": contacts.filter(is_read=False).count(),
        "hire_count": hire_requests.count(),
        "feedbacks_count": feedbacks.count(),
        "research_count": research_list.count(),
        "ai_count": ai_list.count(),
        "analytics": analytics,
    }
    return render(request, "dashboard/dashboard.html", context)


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
    return redirect("dashboard")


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
    return redirect("dashboard")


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
    return redirect("dashboard")


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_delete_skill_view(request, skill_id):
    skill = get_object_or_404(Skill, id=skill_id)
    name = skill.name
    skill.delete()
    messages.success(request, f"Skill '{name}' deleted.")
    return redirect("dashboard")


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_add_project_view(request):
    form = ProjectForm(request.POST, request.FILES)
    if form.is_valid():
        project = form.save()
        messages.success(request, f"Project '{project.title}' deployed to showcase.")
    else:
        _flash_form_errors(request, form)
    return redirect("dashboard")


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_delete_project_view(request, project_id):
    project = get_object_or_404(Project, id=project_id)
    title = project.title
    project.delete()
    messages.success(request, f"Project '{title}' removed.")
    return redirect("dashboard")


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
    return redirect("dashboard")


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_delete_education_view(request, education_id):
    edu = get_object_or_404(Education, id=education_id)
    name = edu.degree_name
    edu.delete()
    messages.success(request, f"Academic credential '{name}' removed.")
    return redirect("dashboard")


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
    return redirect("dashboard")


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_delete_experience_view(request, experience_id):
    exp = get_object_or_404(Experience, id=experience_id)
    role = exp.role
    exp.delete()
    messages.success(request, f"Work experience '{role}' removed.")
    return redirect("dashboard")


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
    return redirect("dashboard")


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
    return redirect("dashboard")


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_delete_ai_lab_view(request, ai_id):
    item = get_object_or_404(AILab, id=ai_id)
    title = item.title
    item.delete()
    messages.success(request, f"AI/ML experiment '{title}' removed.")
    return redirect("dashboard")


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
    return redirect("dashboard")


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
    return redirect("dashboard")


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_delete_research_view(request, research_id):
    item = get_object_or_404(Research, id=research_id)
    title = item.title
    item.delete()
    messages.success(request, f"Research publication '{title}' removed.")
    return redirect("dashboard")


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
    return redirect("dashboard")


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_edit_achievement_view(request, achievement_id):
    ach = get_object_or_404(Achievement, id=achievement_id)
    form = AchievementForm(request.POST, request.FILES, instance=ach)
    if form.is_valid():
        ach = form.save()
        messages.success(request, f"Achievement '{ach.title}' updated.")
    else:
        _flash_form_errors(request, form)
    return redirect("dashboard")


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_delete_achievement_view(request, achievement_id):
    ach = get_object_or_404(Achievement, id=achievement_id)
    title = ach.title
    ach.delete()
    messages.success(request, f"Achievement '{title}' removed.")
    return redirect("dashboard")


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_delete_contact_view(request, contact_id):
    contact = get_object_or_404(Contact, id=contact_id)
    contact.delete()
    messages.success(request, "Transmission deleted.")
    return redirect("dashboard")


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_update_settings_view(request):
    setting = SiteSetting.objects.first() or SiteSetting()
    form = SiteSettingForm(request.POST, instance=setting)
    if form.is_valid():
        form.save()
        messages.success(request, "Global site configuration updated.")
    else:
        _flash_form_errors(request, form)
    return redirect("dashboard")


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
    return redirect("dashboard")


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
    return redirect("dashboard")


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
    return redirect("dashboard")


# ── Drag-and-Drop Reorder API ──────────────────────────────────────────────────
@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_reorder_view(request, item_type):
    if not request.user.is_staff:
        return JsonResponse({"status": "error", "message": "Administrative clearance required."}, status=403)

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
        }

        model = model_map.get(item_type)
        if not model:
            return JsonResponse({"status": "error", "message": f"Unsupported reorder type '{item_type}'."}, status=400)

        for index, item_id in enumerate(order_ids):
            model.objects.filter(id=item_id).update(display_order=index)

        return JsonResponse({"status": "success", "message": f"{item_type.capitalize()} sequence updated successfully."})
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
    return redirect("dashboard")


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
    return redirect("dashboard")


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
    return redirect("dashboard")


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
    return redirect("dashboard")


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_reply_hire_view(request, hire_id):
    if not request.user.is_staff:
        messages.error(request, "Administrative clearance required.")
        return redirect("dashboard")

    hire = get_object_or_404(HireRequest, id=hire_id)
    summary = " ".join((hire.work_details or "").split())[:60]
    default_subject = f"Re: Your project inquiry - {summary}" if summary else "Re: Your project inquiry"
    subject = request.POST.get("subject", "").strip() or default_subject
    message = request.POST.get("message", "").strip()
    status_choice = request.POST.get("status", "").strip()

    if not message:
        messages.error(request, "Reply message body cannot be empty.")
        return redirect("dashboard")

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

    return redirect("dashboard")


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_delete_hire_view(request, hire_id):
    if not request.user.is_staff:
        messages.error(request, "Administrative clearance required.")
        return redirect("dashboard")

    hire = get_object_or_404(HireRequest, id=hire_id)
    client_name = hire.name
    hire.delete()
    messages.success(request, f"Hire proposal from '{client_name}' permanently deleted.")
    return redirect("dashboard")


@login_required(login_url="dashboard_login")
@user_passes_test(lambda u: u.is_staff, login_url="dashboard_login")
@require_POST
def dashboard_reply_contact_view(request, contact_id):
    if not request.user.is_staff:
        messages.error(request, "Administrative clearance required.")
        return redirect("dashboard")

    contact = get_object_or_404(Contact, id=contact_id)
    subject = request.POST.get("subject", "").strip() or f"Re: {contact.subject}"
    message = request.POST.get("message", "").strip()

    if not message:
        messages.error(request, "Reply message body cannot be empty.")
        return redirect("dashboard")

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

    return redirect("dashboard")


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
    return redirect("dashboard")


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
    return redirect("dashboard")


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
    return redirect("dashboard")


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
        messages.error(request, "Administrative clearance required.")
        return redirect("dashboard")

    to_email = request.POST.get("to_email", "").strip()
    recipient_name = request.POST.get("recipient_name", "").strip()
    subject = request.POST.get("subject", "").strip()
    message = request.POST.get("message", "").strip()

    if not to_email or not subject or not message:
        messages.error(request, "Recipient email, subject, and message are required.")
        return redirect("dashboard")

    if "@" not in to_email or "." not in to_email:
        messages.error(request, f"'{to_email}' is not a valid email address.")
        return redirect("dashboard")

    # Process and validate attachments
    attachments = request.FILES.getlist("attachments")
    MAX_TOTAL_SIZE = 25 * 1024 * 1024  # 25 MB
    total_attachment_size = sum(f.size for f in attachments) if attachments else 0

    if total_attachment_size > MAX_TOTAL_SIZE:
        messages.error(request, "Total file attachment size exceeds 25MB limit. Please attach smaller files.")
        return redirect("dashboard")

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

    return redirect("dashboard")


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





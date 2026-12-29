from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.views.decorators.http import require_POST
from django.db.models import Prefetch
from django.conf import settings
from django.utils.http import url_has_allowed_host_and_scheme

from apps.core.email_utils import (
    send_transmission_acknowledgment,
    send_hire_acknowledgment,
    send_acquisition_acknowledgment,
    send_research_acknowledgment,
    send_feedback_acknowledgment,
)
from apps.core.throttle import is_honeypot_filled, is_rate_limited, is_valid_email

from apps.hero.models import Hero
from apps.about.models import About
from apps.skills.models import Skill
from apps.education.models import Education
from apps.experience.models import Experience
from apps.achievements.models import Achievement
from apps.contact.models import Contact, ContactProfile, Feedback, get_active_primary_email
from apps.projects.models import Project, Tag, ProjectAcquisition
from apps.ai_lab.models import AILab
from apps.research.models import Research, ResearchContribution
from apps.hire.models import HireRequest
from apps.site_settings.models import SiteSetting


def home_view(request):
    if request.method == "HEAD":
        from django.http import HttpResponse
        return HttpResponse(status=200)

    hero = Hero.objects.filter(is_active=True).first()
    about = About.objects.first()
    skills = Skill.objects.all().order_by("display_order", "name")
    education_list = Education.objects.filter(is_active=True).order_by("display_order", "-end_date")
    experience_list = Experience.objects.all().order_by("display_order", "-highlight", "-created_at")
    achievements = Achievement.objects.all().order_by("-date")
    feedbacks = Feedback.objects.filter(is_visible=True).order_by("display_order", "-created_at")
    
    # Calculate key metrics
    projects_count = Project.objects.count()
    ai_count = AILab.objects.count()
    research_count = Research.objects.count()

    # Curated items for homepage storytelling preview
    featured_projects = Project.objects.filter(featured=True).prefetch_related("tech_stack", "images")[:3]
    if not featured_projects.exists():
        featured_projects = Project.objects.all().prefetch_related("tech_stack", "images")[:3]
    
    featured_research = Research.objects.filter(status="published").first() or Research.objects.first()
    featured_ai = AILab.objects.first()

    context = {
        "hero": hero,
        "about": about,
        "skills": skills,
        "education": education_list,
        "education_list": education_list,
        "experience": experience_list,
        "experience_list": experience_list,
        "achievements": achievements,
        "feedbacks": feedbacks,
        "projects_count": projects_count,
        "ai_count": ai_count,
        "research_count": research_count,
        "featured_projects": featured_projects,
        "featured_research": featured_research,
        "featured_ai": featured_ai,
    }
    return render(request, "home.html", context)


def projects_view(request):
    projects = Project.objects.all().prefetch_related("tech_stack", "images").order_by("display_order", "-created_at")
    tags = Tag.objects.all().order_by("name")
    context = {
        "projects": projects,
        "tags": tags,
    }
    return render(request, "projects.html", context)


def ai_lab_view(request):
    experiments = AILab.objects.all().order_by("-created_at")
    context = {
        "experiments": experiments,
        "models": experiments,
    }
    return render(request, "ai_lab.html", context)


def research_view(request):
    research_list = list(Research.objects.all().order_by("-created_at"))
    published_research = [r for r in research_list if r.status == "published"]
    other_research = [r for r in research_list if r.status != "published"]
    context = {
        "research_list": research_list,
        "published_research": published_research,
        "other_research": other_research,
    }
    return render(request, "research.html", context)


def contact_view(request):
    profiles = ContactProfile.objects.filter(is_active=True).order_by("display_order", "title")
    site_setting = SiteSetting.objects.first()
    primary_email = get_active_primary_email()

    context = {
        "profiles": profiles,
        "primary_email": primary_email,
        "site_setting": site_setting,
    }
    return render(request, "contact.html", context)


def cv_redirect_view(request):
    """Redirects /cv/ to the uploaded CV PDF if configured, otherwise to /contact/."""
    site_setting = SiteSetting.objects.first()
    if site_setting and site_setting.cv_file:
        return redirect(site_setting.cv_file.url)
    messages.info(request, "CV PDF has not been uploaded yet. Feel free to request a copy via email.")
    return redirect("contact")


@require_POST
def submit_contact_view(request):
    if is_honeypot_filled(request):
        messages.success(request, "Message sent successfully. Thank you for reaching out.")
        return redirect("contact")

    if is_rate_limited(request, "submit_contact", limit=5, window_seconds=600):
        messages.error(request, "Too many submissions. Please wait a few minutes and try again.")
        return redirect("contact")

    name = request.POST.get("name", "").strip()[:120]
    email = request.POST.get("email", "").strip()[:254]
    subject = request.POST.get("subject", "").strip()[:200]
    message = request.POST.get("message", "").strip()[:5000]

    if not name or not email or not message:
        messages.error(request, "Please provide your name, email, and message.")
        return redirect("contact")

    if not is_valid_email(email):
        messages.error(request, "Please provide a valid email address.")
        return redirect("contact")

    Contact.objects.create(
        name=name,
        email=email,
        subject=subject or "General Inquiry",
        message=message
    )

    # Dispatch transmission acknowledgment to visitor and notification to admin
    send_transmission_acknowledgment(name=name, email=email, subject=subject, message=message)

    messages.success(request, "Message sent successfully. Thank you for reaching out.")
    return redirect("contact")


@require_POST
def submit_feedback_view(request):
    if is_honeypot_filled(request):
        messages.success(request, "Thank you! Your review has been submitted successfully.")
        return redirect("home")

    if is_rate_limited(request, "submit_feedback", limit=5, window_seconds=600):
        messages.error(request, "Too many submissions. Please wait a few minutes and try again.")
        return redirect("home")

    name = request.POST.get("name", "").strip()[:120]
    email = request.POST.get("email", "").strip()[:254]
    profession = request.POST.get("profession", "").strip()[:120]
    rating_val = request.POST.get("rating", "5")
    comment = request.POST.get("comment", "").strip()[:3000]

    try:
        rating = int(rating_val)
        if rating < 1 or rating > 5:
            rating = 5
    except ValueError:
        rating = 5

    if not name or not comment:
        messages.error(request, "Name and review comment are required.")
        return redirect("home")

    if email and not is_valid_email(email):
        messages.error(request, "Please provide a valid email address.")
        return redirect("home")

    Feedback.objects.create(
        name=name,
        email=email,
        profession=profession,
        rating=rating,
        comment=comment,
        is_visible=False
    )

    # Dispatch thank-you email to reviewer (if email provided) and notification to admin
    send_feedback_acknowledgment(name=name, email=email, profession=profession, rating=rating, comment=comment)

    messages.success(request, "Thank you! Your review has been submitted successfully.")
    return redirect("home")


def _safe_redirect_target(request, fallback="home"):
    allowed_hosts = {request.get_host()}
    for candidate in (request.POST.get("next", "").strip(), request.META.get("HTTP_REFERER", "").strip()):
        if candidate and url_has_allowed_host_and_scheme(
            candidate,
            allowed_hosts=allowed_hosts,
            require_https=request.is_secure(),
        ):
            return candidate
    return fallback


@require_POST
def submit_hire_request_view(request):
    target = _safe_redirect_target(request, fallback="home")

    if is_honeypot_filled(request):
        messages.success(request, "Your proposal has been securely logged. I will review and follow up promptly.")
        return redirect(target)

    if is_rate_limited(request, "submit_hire_request", limit=5, window_seconds=600):
        messages.error(request, "Too many submissions. Please wait a few minutes and try again.")
        return redirect(target)

    name = request.POST.get("name", "").strip()[:120]
    email = request.POST.get("email", "").strip()[:254]
    work_details = request.POST.get("work_details", "").strip()[:5000]
    proposed_rate = request.POST.get("proposed_rate", "0").strip()
    rate_type = request.POST.get("rate_type", "hourly").strip()[:20]
    currency = request.POST.get("currency", "USD").strip().upper()[:10]
    duration = request.POST.get("duration", "").strip()[:120]
    message = request.POST.get("message", "").strip()[:5000]

    valid_rate_types = {choice[0] for choice in HireRequest.RATE_TYPE_CHOICES}
    valid_currencies = {choice[0] for choice in HireRequest.CURRENCY_CHOICES}

    if rate_type not in valid_rate_types:
        messages.error(request, "Please select a valid rate type.")
        return redirect(target)

    if currency not in valid_currencies:
        messages.error(request, "Please select a valid currency (USD or BDT).")
        return redirect(target)

    try:
        rate_decimal = float(proposed_rate)
        if rate_decimal < 0:
            rate_decimal = 0.0
    except ValueError:
        rate_decimal = 0.0

    if not name or not email or not work_details:
        messages.error(request, "Please fill in all required engagement details.")
        return redirect(target)

    if not is_valid_email(email):
        messages.error(request, "Please provide a valid email address.")
        return redirect(target)

    HireRequest.objects.create(
        name=name,
        email=email,
        work_details=work_details,
        proposed_rate=rate_decimal,
        currency=currency,
        rate_type=rate_type,
        duration=duration or "TBD",
        message=message
    )

    # Dispatch engagement confirmation to client and alert to admin
    send_hire_acknowledgment(
        name=name,
        email=email,
        work_details=work_details,
        proposed_rate=rate_decimal,
        rate_type=rate_type,
        duration=duration,
        message=message,
        currency=currency,
    )

    messages.success(request, "Your proposal has been securely logged. I will review and follow up promptly.")
    return redirect(target)


@require_POST
def submit_acquisition_view(request):
    if is_honeypot_filled(request):
        messages.success(request, "Acquisition inquiry received. Our team will contact you shortly.")
        return redirect("projects")

    if is_rate_limited(request, "submit_acquisition", limit=5, window_seconds=600):
        messages.error(request, "Too many submissions. Please wait a few minutes and try again.")
        return redirect("projects")

    project_id = request.POST.get("project_id")
    email = request.POST.get("email", "").strip()[:254]
    phone = request.POST.get("phone", "").strip()[:20]
    message = request.POST.get("message", "").strip()[:5000]

    project = get_object_or_404(Project, id=project_id)
    if not email or not is_valid_email(email):
        messages.error(request, "A valid email address is required for acquisition inquiries.")
        return redirect("projects")

    ProjectAcquisition.objects.create(
        project=project,
        email=email,
        phone=phone,
        message=message
    )

    # Dispatch acquisition confirmation to inquirer and alert to admin
    send_acquisition_acknowledgment(email=email, phone=phone, message=message, project_title=project.title)

    messages.success(request, f"Acquisition inquiry for '{project.title}' received. Our team will contact you shortly.")
    return redirect("projects")


@require_POST
def submit_research_contribution_view(request):
    if is_honeypot_filled(request):
        messages.success(request, "Contribution request submitted successfully.")
        return redirect("research")

    if is_rate_limited(request, "submit_research_contribution", limit=5, window_seconds=600):
        messages.error(request, "Too many submissions. Please wait a few minutes and try again.")
        return redirect("research")

    research_id = request.POST.get("research_id")
    email = request.POST.get("email", "").strip()[:254]
    message = request.POST.get("message", "").strip()[:5000]

    research = get_object_or_404(Research, id=research_id)
    if not email or not message:
        messages.error(request, "Email and proposed contribution details are required.")
        return redirect("research")

    if not is_valid_email(email):
        messages.error(request, "Please provide a valid email address.")
        return redirect("research")

    ResearchContribution.objects.create(
        research=research,
        email=email,
        message=message
    )

    # Dispatch research collaboration confirmation to contributor and alert to admin
    send_research_acknowledgment(email=email, message=message, research_title=research.title)

    messages.success(request, f"Contribution request for '{research.title}' submitted successfully.")
    return redirect("research")


@require_POST
def submit_ai_lab_collaboration_view(request):
    if is_honeypot_filled(request):
        messages.success(request, "Collaboration inquiry submitted successfully. Thank you for reaching out.")
        return redirect("ai_lab")

    if is_rate_limited(request, "submit_ai_lab_collaboration", limit=5, window_seconds=600):
        messages.error(request, "Too many submissions. Please wait a few minutes and try again.")
        return redirect("ai_lab")

    ai_id = request.POST.get("ai_id")
    name = request.POST.get("name", "").strip()[:120]
    email = request.POST.get("email", "").strip()[:254]
    message = request.POST.get("message", "").strip()[:4500]

    model = get_object_or_404(AILab, id=ai_id)
    if not email or not message or not name:
        messages.error(request, "Name, email, and proposed collaboration details are required.")
        return redirect("ai_lab")

    if not is_valid_email(email):
        messages.error(request, "Please provide a valid email address.")
        return redirect("ai_lab")

    subject = f"[AI/ML Lab Collaboration] {model.title}"[:200]
    formatted_message = f"Proposed collaboration regarding AI/ML Experiment: {model.title}\n\nScope:\n{message}"

    Contact.objects.create(
        name=name,
        email=email,
        subject=subject,
        message=formatted_message,
    )

    # Dispatch transmission acknowledgment to visitor and notification to admin
    send_transmission_acknowledgment(
        name=name,
        email=email,
        subject=subject,
        message=formatted_message,
    )

    messages.success(request, f"Collaboration inquiry for '{model.title}' submitted successfully. Thank you for reaching out.")
    return redirect("ai_lab")

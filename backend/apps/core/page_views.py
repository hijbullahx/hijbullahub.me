import datetime
import json
from collections import OrderedDict
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.views.decorators.http import require_POST
from django.db.models import Prefetch
from django.conf import settings
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme

from apps.core.models import NewsItem
from apps.core.site_content import get_site_content_bundle

from apps.core.email_utils import (
    dispatch_email_async,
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


def _compute_highlights(highlight_rows):
    """Computes exact, truthful facts from DB rows without '+' or rounding up (§5.1)."""
    published_papers_count = Research.objects.filter(
        status="published",
        publication_type__in=["conference", "journal"],
    ).count()
    live_projects_count = Project.objects.filter(is_live=True).exclude(live_link="").count()
    total_projects_count = Project.objects.count()

    earliest_exp = (
        Experience.objects.exclude(start_date__isnull=True)
        .order_by("start_date")
        .values_list("start_date", flat=True)
        .first()
    )
    years_exp = 0
    if earliest_exp:
        delta_days = max(0, (timezone.localdate() - earliest_exp).days)
        years_exp = delta_days // 365

    computed = []
    for row in highlight_rows:
        if row.source == "published_papers":
            if published_papers_count > 0:
                computed.append({"value": str(published_papers_count), "label": row.label})
        elif row.source == "live_projects":
            if live_projects_count > 0:
                computed.append({"value": str(live_projects_count), "label": row.label})
        elif row.source == "total_projects":
            if total_projects_count > 0:
                computed.append({"value": str(total_projects_count), "label": row.label})
        elif row.source == "years_experience":
            if years_exp > 0:
                computed.append({"value": str(years_exp), "label": row.label})
        elif row.source == "manual":
            val = (row.manual_value or "").strip()
            if val:
                computed.append({"value": val, "label": row.label})
    return computed


def _build_unified_timeline(experience_list, education_list, limit=10):
    """Combines Experience and Education into a single newest-first timeline (§5.1 #7)."""
    entries = []
    min_date = datetime.date(1900, 1, 1)

    for exp in experience_list:
        sort_date = exp.end_date or exp.start_date or (exp.created_at.date() if exp.created_at else min_date)
        if exp.start_date and not exp.end_date:
            sort_date = timezone.localdate()
        entries.append({
            "sort_date": sort_date,
            "title": exp.role,
            "organization": exp.organization,
            "period": exp.display_period,
            "location": exp.location,
            "description": exp.description,
        })

    for edu in education_list:
        sort_date = edu.end_date or edu.start_date or min_date
        if edu.is_current:
            sort_date = timezone.localdate()
        desc_parts = []
        if edu.result:
            desc_parts.append(edu.result)
        if edu.thesis_title:
            thesis_line = f"Thesis: {edu.thesis_title}"
            if edu.advisor:
                thesis_line += f" (Advisor: {edu.advisor})"
            desc_parts.append(thesis_line)
        elif edu.advisor:
            desc_parts.append(f"Advisor: {edu.advisor}")
        if edu.description:
            desc_parts.append(edu.description)
        entries.append({
            "sort_date": sort_date,
            "title": edu.degree_name,
            "organization": edu.institution_name,
            "period": edu.passing_year,
            "location": edu.location or "",
            "description": " · ".join(desc_parts),
        })

    entries.sort(key=lambda item: item["sort_date"], reverse=True)
    return entries[:limit]


def _build_hero_socials(site_setting, active_channels, primary_email):
    """Builds small accessible social icon links for Hero from SiteSetting / ContactProfile."""
    links = []
    seen = set()

    def add_link(icon, label, href):
        if href and icon not in seen:
            seen.add(icon)
            links.append({"icon": icon, "label": label, "href": href})

    if site_setting:
        if site_setting.github_url:
            add_link("github", "GitHub", site_setting.github_url)
        elif site_setting.github_username:
            add_link("github", "GitHub", f"https://github.com/{site_setting.github_username.strip('/')}")
        if site_setting.linkedin_url:
            add_link("linkedin", "LinkedIn", site_setting.linkedin_url)
        if site_setting.scholar_url:
            add_link("scholar", "Google Scholar", site_setting.scholar_url)
        if site_setting.orcid_url:
            add_link("orcid", "ORCID", site_setting.orcid_url)

    for ch in active_channels:
        if ch.icon_type == "github":
            add_link("github", ch.title or "GitHub", ch.formatted_link)
        elif ch.icon_type == "linkedin":
            add_link("linkedin", ch.title or "LinkedIn", ch.formatted_link)

    if primary_email:
        add_link("mail", f"Email {primary_email}", f"mailto:{primary_email}")

    return links


def _resolve_display_owner_name(hero, site_setting) -> str:
    """
    Returns properly cased owner name for Hero and CV headings (P9-7).
    Avoids shouting ALL-CAPS legacy Hero.name when SiteSetting has proper title casing.
    """
    hero_name = (getattr(hero, "name", "") or "").strip()
    brand = (getattr(site_setting, "brand_text", "") or getattr(site_setting, "site_title", "") or "").strip()
    if hero_name and not hero_name.isupper():
        return hero_name
    if brand and not brand.isupper():
        return brand
    if hero_name:
        return hero_name.title()
    return "Md. Taher Bin Omar Hijbullah"


def home_view(request):
    bundle = get_site_content_bundle()
    hero = bundle.get("global_hero")
    site_setting = bundle.get("global_site_setting")
    active_channels = bundle.get("global_active_channels") or []
    primary_email = bundle.get("global_primary_email") or ""
    page_content = (bundle.get("site_pages") or {}).get("home")
    home_sections = bundle.get("site_home_sections") or []
    section_limits = {s.key: max(1, s.item_limit or 3) for s in home_sections}

    about = About.objects.first()
    currently_items = []
    if about and about.mission_statement:
        currently_items = [
            line.strip().lstrip("-•* ").strip()
            for line in about.mission_statement.splitlines()
            if line.strip()
        ][: section_limits.get("about", 3)]

    skills = list(Skill.objects.all().order_by("display_order", "category", "name"))
    grouped_skills = OrderedDict()
    for skill in skills:
        cat = (skill.category or "General").strip()
        grouped_skills.setdefault(cat, []).append(skill.name)
    skill_groups = [
        {"category": cat, "items": names}
        for cat, names in grouped_skills.items()
    ]

    projects_limit = section_limits.get("projects", 3)
    featured_projects = list(
        Project.objects.filter(featured=True)
        .prefetch_related("tech_stack", "images")
        .order_by("display_order", "-created_at")[:projects_limit]
    )
    if not featured_projects:
        featured_projects = list(
            Project.objects.all()
            .prefetch_related("tech_stack", "images")
            .order_by("display_order", "-created_at")[:projects_limit]
        )

    research_limit = section_limits.get("research", 3)
    home_research = list(Research.objects.all().order_by("-year", "-created_at")[:research_limit])

    experience_list = list(Experience.objects.all().order_by("-start_date", "display_order", "-created_at"))
    education_list = list(Education.objects.filter(is_active=True).order_by("display_order", "-end_date"))
    timeline_items = _build_unified_timeline(
        experience_list,
        education_list,
        limit=section_limits.get("timeline", 10),
    )
    if not experience_list and education_list:
        timeline_heading_override = "Education"
    elif experience_list and not education_list:
        timeline_heading_override = "Experience"
    else:
        timeline_heading_override = ""

    feedbacks = list(
        Feedback.objects.filter(is_visible=True)
        .order_by("display_order", "-created_at")[: section_limits.get("testimonials", 6)]
    )
    achievements = list(
        Achievement.objects.all().order_by("-date", "-created_at")[: section_limits.get("achievements", 8)]
    )
    news_items = list(
        NewsItem.objects.filter(is_visible=True).order_by("-date", "-id")[: section_limits.get("news", 5)]
    )
    research_interests = site_setting.research_interests_list if site_setting else []

    computed_highlights = _compute_highlights(
        (bundle.get("site_highlights") or [])[: section_limits.get("highlights", 4)]
    )
    hero_socials = _build_hero_socials(site_setting, active_channels, primary_email)

    # Structured JSON-LD Person graph for the home page (§8)
    person_name = (
        (hero.name if hero and hero.name else "")
        or (getattr(site_setting, "site_title", "") or "")
        or "Md. Taher Bin Omar Hijbullah"
    ).strip()
    person_schema = {
        "@context": "https://schema.org",
        "@type": "Person",
        "name": person_name,
        "url": request.build_absolute_uri("/"),
    }
    job_title = (getattr(site_setting, "job_title", "") or "").strip()
    if job_title:
        person_schema["jobTitle"] = job_title
    summary_text = (getattr(site_setting, "summary", "") or getattr(site_setting, "meta_description", "") or "").strip()
    if summary_text:
        person_schema["description"] = summary_text
    if hero and hero.profile_image:
        person_schema["image"] = request.build_absolute_uri(hero.profile_image.url)

    alumni_institutions = []
    seen_inst = set()
    for edu in education_list:
        inst = (edu.institution_name or "").strip()
        if inst and inst.lower() not in seen_inst:
            seen_inst.add(inst.lower())
            alumni_institutions.append({"@type": "CollegeOrUniversity", "name": inst})
    if not alumni_institutions:
        alumni_institutions.append(
            {
                "@type": "CollegeOrUniversity",
                "name": "IUBAT — International University of Business Agriculture and Technology",
            }
        )
    person_schema["alumniOf"] = alumni_institutions[0] if len(alumni_institutions) == 1 else alumni_institutions

    same_as = []
    for item in hero_socials:
        href = (item.get("href") or "").strip()
        if href.startswith(("http://", "https://")) and href not in same_as:
            same_as.append(href)
    if same_as:
        person_schema["sameAs"] = same_as

    person_json_ld = json.dumps(person_schema, ensure_ascii=False).replace("</", "<\\/")

    context = {
        "page_content": page_content,
        "home_sections": home_sections,
        "hero": hero,
        "display_owner_name": _resolve_display_owner_name(hero, site_setting),
        "about": about,
        "currently_items": currently_items,
        "computed_highlights": computed_highlights,
        "hero_socials": hero_socials,
        "featured_projects": featured_projects,
        "home_research": home_research,
        "skill_groups": skill_groups,
        "timeline_items": timeline_items,
        "timeline_heading_override": timeline_heading_override,
        "achievements": achievements,
        "news_items": news_items,
        "research_interests": research_interests,
        "feedbacks": feedbacks,
        "person_json_ld": person_json_ld,
    }
    return render(request, "home.html", context)


def projects_view(request):
    bundle = get_site_content_bundle()
    page_content = (bundle.get("site_pages") or {}).get("projects")
    projects = list(
        Project.objects.all()
        .prefetch_related("tech_stack", "images")
        .order_by("display_order", "-created_at")
    )
    tags = Tag.objects.filter(projects__isnull=False).distinct().order_by("name")
    context = {
        "page_content": page_content,
        "projects": projects,
        "tags": tags,
    }
    return render(request, "projects.html", context)


def project_detail_view(request, slug):
    project = get_object_or_404(
        Project.objects.prefetch_related("tech_stack", "images"),
        slug=slug,
    )
    bundle = get_site_content_bundle()
    site_setting = bundle.get("global_site_setting")

    # Determine next project in display order (wraps around when >= 2 projects exist)
    ordered_projects = list(Project.objects.all().order_by("display_order", "-created_at").only("id", "slug", "title"))
    next_project = None
    if len(ordered_projects) > 1:
        ids = [p.id for p in ordered_projects]
        if project.id in ids:
            idx = ids.index(project.id)
            next_project = ordered_projects[(idx + 1) % len(ordered_projects)]

    gallery_images = list(project.images.all())
    cover_image_url = ""
    if project.featured_image:
        cover_image_url = project.featured_image.url
    elif gallery_images:
        cover_image_url = gallery_images[0].image.url

    meta_desc = (project.short_description or project.full_description or "").strip()[:155]
    owner_name = (getattr(site_setting, "site_title", "") or "Md. Taher Bin Omar Hijbullah").strip()

    architecture_lines = [
        line.strip().lstrip("-•* ").strip()
        for line in (project.architecture_overview or "").splitlines()
        if line.strip()
    ]

    schema_data = {
        "@context": "https://schema.org",
        "@type": "SoftwareSourceCode" if project.github_link else "CreativeWork",
        "name": project.title,
        "description": meta_desc,
        "author": {"@type": "Person", "name": owner_name},
        "url": request.build_absolute_uri(),
    }
    if project.github_link:
        schema_data["codeRepository"] = project.github_link
    if project.live_link:
        schema_data["sameAs"] = project.live_link
    if project.year:
        schema_data["datePublished"] = str(project.year)
    if cover_image_url:
        schema_data["image"] = request.build_absolute_uri(cover_image_url)
    tech_names = [t.name for t in project.tech_stack.all()]
    if tech_names:
        schema_data["keywords"] = ", ".join(tech_names)

    context = {
        "project": project,
        "gallery_images": gallery_images,
        "cover_image_url": cover_image_url,
        "architecture_lines": architecture_lines,
        "next_project": next_project,
        "meta_desc": meta_desc,
        "project_json_ld": json.dumps(schema_data, ensure_ascii=False).replace("</", "<\\/"),
    }
    return render(request, "project_detail.html", context)


def research_view(request):
    bundle = get_site_content_bundle()
    page_content = (bundle.get("site_pages") or {}).get("research")
    site_setting = bundle.get("global_site_setting")
    research_interests = site_setting.research_interests_list if site_setting else []

    research_list = list(Research.objects.all().order_by("-year", "-created_at"))
    published_research = [r for r in research_list if r.status == "published"]
    other_research = [r for r in research_list if r.status != "published"]
    experiments = list(AILab.objects.all().order_by("-created_at"))

    # Structured JSON-LD ScholarlyArticle graph for publications (§8)
    article_schemas = []
    for paper in research_list:
        item = {
            "@type": "ScholarlyArticle",
            "headline": paper.title,
        }
        if paper.authors_list:
            item["author"] = [{"@type": "Person", "name": name} for name in paper.authors_list]
        if paper.year:
            item["datePublished"] = str(paper.year)
        if paper.venue:
            item["isPartOf"] = {"@type": "PublicationEvent", "name": paper.venue}
        if paper.doi_url:
            item["sameAs"] = paper.doi_url
            item["identifier"] = paper.doi
        elif paper.paper_link:
            item["url"] = paper.paper_link
        if paper.abstract:
            item["abstract"] = paper.abstract
        article_schemas.append(item)

    research_json_ld = ""
    if article_schemas:
        graph_payload = {"@context": "https://schema.org", "@graph": article_schemas}
        research_json_ld = json.dumps(graph_payload, ensure_ascii=False).replace("</", "<\\/")

    context = {
        "page_content": page_content,
        "research_list": research_list,
        "published_research": published_research,
        "other_research": other_research,
        "experiments": experiments,
        "has_experiment_datasets": any((e.dataset_name or "").strip() for e in experiments),
        "research_interests": research_interests,
        "research_json_ld": research_json_ld,
    }
    return render(request, "research.html", context)


def updates_view(request):
    """Dedicated Updates & Honors page: dated News/Milestones + Honors, Awards & Certifications."""
    bundle = get_site_content_bundle()
    page_content = (bundle.get("site_pages") or {}).get("updates")
    news_items = list(NewsItem.objects.filter(is_visible=True).order_by("-date", "-id"))
    achievements = list(Achievement.objects.all().order_by("-date", "-created_at"))

    context = {
        "page_content": page_content,
        "news_items": news_items,
        "achievements": achievements,
    }
    return render(request, "updates.html", context)


def contact_view(request):
    bundle = get_site_content_bundle()
    page_content = (bundle.get("site_pages") or {}).get("contact")
    site_setting = bundle.get("global_site_setting")
    profiles = bundle.get("global_active_channels") or []
    primary_email = bundle.get("global_primary_email") or get_active_primary_email()
    inquiry_types = bundle.get("site_inquiry_types") or []

    requested_type = (request.GET.get("type") or "").strip().lower()
    valid_keys = {t.key for t in inquiry_types}
    selected_inquiry_type = requested_type if requested_type in valid_keys else (inquiry_types[0].key if inquiry_types else "general")

    direct_links = _build_hero_socials(site_setting, profiles, "")
    phone_profiles = [p for p in profiles if p.display_phone_number]

    context = {
        "page_content": page_content,
        "profiles": profiles,
        "direct_links": direct_links,
        "phone_profiles": phone_profiles,
        "primary_email": primary_email,
        "site_setting": site_setting,
        "inquiry_types": inquiry_types,
        "selected_inquiry_type": selected_inquiry_type,
        "sent_success": request.GET.get("sent") == "1",
    }
    return render(request, "contact.html", context)


def cv_view(request):
    """Dedicated, print-ready Curriculum Vitae page with optional PDF download (§10.2)."""
    bundle = get_site_content_bundle()
    hero = bundle.get("global_hero")
    site_setting = bundle.get("global_site_setting")
    active_channels = bundle.get("global_active_channels") or []
    primary_email = bundle.get("global_primary_email") or get_active_primary_email()
    page_content = (bundle.get("site_pages") or {}).get("cv")

    education_list = list(Education.objects.filter(is_active=True).order_by("display_order", "-end_date"))
    experience_list = list(Experience.objects.all().order_by("-start_date", "display_order", "-created_at"))
    research_list = list(Research.objects.all().order_by("-year", "-created_at"))
    projects_list = list(Project.objects.all().prefetch_related("tech_stack").order_by("display_order", "-created_at")[:8])
    achievements = list(Achievement.objects.all().order_by("-date", "-created_at"))
    research_interests = site_setting.research_interests_list if site_setting else []

    skills = list(Skill.objects.all().order_by("display_order", "category", "name"))
    grouped_skills = OrderedDict()
    for skill in skills:
        cat = (skill.category or "General").strip()
        grouped_skills.setdefault(cat, []).append(skill.name)
    skill_groups = [{"category": cat, "items": names} for cat, names in grouped_skills.items()]

    cv_socials = _build_hero_socials(site_setting, active_channels, primary_email)

    context = {
        "page_content": page_content,
        "hero": hero,
        "display_owner_name": _resolve_display_owner_name(hero, site_setting),
        "site_setting": site_setting,
        "primary_email": primary_email,
        "cv_socials": cv_socials,
        "research_interests": research_interests,
        "education_list": education_list,
        "experience_list": experience_list,
        "research_list": research_list,
        "projects_list": projects_list,
        "achievements": achievements,
        "skill_groups": skill_groups,
    }
    return render(request, "cv.html", context)


def cv_redirect_view(request):
    """Redirects /cv/download/ to the uploaded CV PDF if configured, otherwise to /cv/."""
    site_setting = SiteSetting.objects.first()
    if site_setting and site_setting.cv_file:
        return redirect(site_setting.cv_file.url)
    messages.info(request, "CV PDF has not been uploaded yet. You can print or save this page as PDF.")
    return redirect("cv")


@require_POST
def submit_contact_view(request):
    from django.urls import reverse

    success_url = f"{reverse('contact')}?sent=1"

    if is_honeypot_filled(request):
        return redirect(success_url)

    if is_rate_limited(request, "submit_contact", limit=5, window_seconds=600):
        messages.error(request, "Too many submissions. Please wait a few minutes and try again.")
        return redirect("contact")

    bundle = get_site_content_bundle()
    active_types = bundle.get("site_inquiry_types") or []
    valid_type_map = {t.key: t for t in active_types}
    fallback_keys = {choice[0] for choice in Contact.INQUIRY_TYPE_CHOICES}

    name = request.POST.get("name", "").strip()[:120]
    email = request.POST.get("email", "").strip()[:254]
    inquiry_type = request.POST.get("inquiry_type", "general").strip().lower()[:20] or "general"
    subject = request.POST.get("subject", "").strip()[:200]
    message = request.POST.get("message", "").strip()[:5000]
    budget = request.POST.get("budget", "").strip()[:120]
    timeline = request.POST.get("timeline", "").strip()[:120]

    if inquiry_type not in valid_type_map and inquiry_type not in fallback_keys:
        inquiry_type = "general"

    type_obj = valid_type_map.get(inquiry_type)
    if type_obj and not type_obj.show_budget_fields:
        budget = ""
        timeline = ""

    if not name or not email or not message:
        messages.error(request, "Please provide your name, email, and message.")
        return redirect("contact")

    if not is_valid_email(email):
        messages.error(request, "Please provide a valid email address.")
        return redirect("contact")

    default_subject = type_obj.label if type_obj else "General Inquiry"
    final_subject = subject or default_subject

    Contact.objects.create(
        name=name,
        email=email,
        inquiry_type=inquiry_type,
        subject=final_subject,
        message=message,
        budget=budget,
        timeline=timeline,
    )

    dispatch_email_async(
        send_transmission_acknowledgment,
        name=name,
        email=email,
        subject=final_subject,
        message=message,
        inquiry_type=inquiry_type,
        budget=budget,
        timeline=timeline,
    )

    return redirect(success_url)


def endorse_view(request):
    """Unlisted, shareable endorsement/testimonial submission page (pending admin approval)."""
    bundle = get_site_content_bundle()
    hero = bundle.get("global_hero")
    site_setting = bundle.get("global_site_setting")

    context = {
        "display_owner_name": _resolve_display_owner_name(hero, site_setting),
        "sent_success": request.GET.get("sent") == "1",
    }
    return render(request, "endorse.html", context)


@require_POST
def submit_feedback_view(request):
    target = _safe_redirect_target(request, fallback="home")

    if is_honeypot_filled(request):
        messages.success(request, "Thank you! Your review has been submitted successfully.")
        return redirect(target)

    if is_rate_limited(request, "submit_feedback", limit=5, window_seconds=600):
        messages.error(request, "Too many submissions. Please wait a few minutes and try again.")
        return redirect(target)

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
        return redirect(target)

    if email and not is_valid_email(email):
        messages.error(request, "Please provide a valid email address.")
        return redirect(target)

    Feedback.objects.create(
        name=name,
        email=email,
        profession=profession,
        rating=rating,
        comment=comment,
        is_visible=False
    )

    # Dispatch thank-you email to reviewer (if email provided) and notification to admin
    dispatch_email_async(
        send_feedback_acknowledgment,
        name=name,
        email=email,
        profession=profession,
        rating=rating,
        comment=comment,
    )

    messages.success(request, "Thank you! Your review has been submitted successfully.")
    return redirect(target)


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
    dispatch_email_async(
        send_hire_acknowledgment,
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
    dispatch_email_async(
        send_acquisition_acknowledgment,
        email=email,
        phone=phone,
        message=message,
        project_title=project.title,
    )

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
    dispatch_email_async(
        send_research_acknowledgment,
        email=email,
        message=message,
        research_title=research.title,
    )

    messages.success(request, f"Contribution request for '{research.title}' submitted successfully.")
    return redirect("research")


@require_POST
def submit_ai_lab_collaboration_view(request):
    target_url = "/research/#experiments"
    if is_honeypot_filled(request):
        messages.success(request, "Collaboration inquiry submitted successfully. Thank you for reaching out.")
        return redirect(target_url)

    if is_rate_limited(request, "submit_ai_lab_collaboration", limit=5, window_seconds=600):
        messages.error(request, "Too many submissions. Please wait a few minutes and try again.")
        return redirect(target_url)

    ai_id = request.POST.get("ai_id")
    name = request.POST.get("name", "").strip()[:120]
    email = request.POST.get("email", "").strip()[:254]
    message = request.POST.get("message", "").strip()[:4500]

    model = get_object_or_404(AILab, id=ai_id)
    if not email or not message or not name:
        messages.error(request, "Name, email, and proposed collaboration details are required.")
        return redirect(target_url)

    if not is_valid_email(email):
        messages.error(request, "Please provide a valid email address.")
        return redirect(target_url)

    subject = f"[AI/ML Lab Collaboration] {model.title}"[:200]
    formatted_message = f"Proposed collaboration regarding AI/ML Experiment: {model.title}\n\nScope:\n{message}"

    Contact.objects.create(
        name=name,
        email=email,
        inquiry_type="research",
        subject=subject,
        message=formatted_message,
    )

    # Dispatch transmission acknowledgment to visitor and notification to admin
    dispatch_email_async(
        send_transmission_acknowledgment,
        name=name,
        email=email,
        subject=subject,
        message=formatted_message,
    )

    messages.success(request, f"Collaboration inquiry for '{model.title}' submitted successfully. Thank you for reaching out.")
    return redirect(target_url)

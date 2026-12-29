from django.db import migrations


def migrate_legacy_inquiries_to_contact(apps, schema_editor):
    Contact = apps.get_model("contact", "Contact")
    HireRequest = apps.get_model("hire", "HireRequest")
    ProjectAcquisition = apps.get_model("projects", "ProjectAcquisition")
    ResearchContribution = apps.get_model("research", "ResearchContribution")

    # 1. Copy HireRequest rows into Contact (inquiry_type="freelance")
    for hire in HireRequest.objects.all():
        summary = " ".join((hire.work_details or "").split())[:140]
        subject = f"[Migrated Hire] {summary}"[:200] if summary else "[Migrated Hire] Project Inquiry"
        curr = (getattr(hire, "currency", None) or "USD").upper()
        sym = "৳" if curr == "BDT" else "$"
        budget_str = (
            f"{sym}{hire.proposed_rate:,.2f} {curr} ({hire.rate_type})"
            if hire.proposed_rate and hire.proposed_rate > 0
            else "Negotiable"
        )[:120]
        body_parts = [f"Work Scope:\n{hire.work_details}"]
        if hire.message:
            body_parts.append(f"Additional Notes:\n{hire.message}")
        full_message = "\n\n".join(body_parts)

        if not Contact.objects.filter(email=hire.email, subject=subject, inquiry_type="freelance").exists():
            Contact.objects.create(
                name=(hire.name or hire.email)[:120],
                email=hire.email,
                inquiry_type="freelance",
                subject=subject,
                message=full_message,
                budget=budget_str,
                timeline=(hire.duration or "")[:120],
                is_read=hire.is_read,
                admin_reply=hire.admin_reply or "",
                replied_at=hire.replied_at,
            )

    # 2. Copy ProjectAcquisition rows into Contact (inquiry_type="freelance")
    for acq in ProjectAcquisition.objects.select_related("project").all():
        proj_title = acq.project.title if acq.project_id else "Project"
        subject = f"[Migrated Project Inquiry] {proj_title}"[:200]
        parts = []
        if acq.phone:
            parts.append(f"Phone: {acq.phone}")
        if acq.message:
            parts.append(acq.message)
        full_message = "\n\n".join(parts) or f"Project inquiry for {proj_title}"

        if not Contact.objects.filter(email=acq.email, subject=subject, inquiry_type="freelance").exists():
            Contact.objects.create(
                name=(acq.email.split("@")[0] or "Visitor")[:120],
                email=acq.email,
                inquiry_type="freelance",
                subject=subject,
                message=full_message,
                is_read=acq.is_read,
            )

    # 3. Copy ResearchContribution rows into Contact (inquiry_type="research")
    for contrib in ResearchContribution.objects.select_related("research").all():
        res_title = contrib.research.title if contrib.research_id else "Research"
        subject = f"[Migrated Research] {res_title}"[:200]
        full_message = contrib.message or f"Research collaboration request for {res_title}"

        if not Contact.objects.filter(email=contrib.email, subject=subject, inquiry_type="research").exists():
            Contact.objects.create(
                name=(contrib.email.split("@")[0] or "Researcher")[:120],
                email=contrib.email,
                inquiry_type="research",
                subject=subject,
                message=full_message,
                is_read=contrib.is_read,
            )


class Migration(migrations.Migration):

    dependencies = [
        ("contact", "0011_contact_budget_contact_inquiry_type_contact_timeline"),
        ("hire", "0003_hirerequest_currency"),
        ("projects", "0006_project_is_live_project_outcome_project_role_and_more"),
        ("research", "0006_research_authors_alter_research_contributors"),
    ]

    operations = [
        migrations.RunPython(migrate_legacy_inquiries_to_contact, migrations.RunPython.noop),
    ]

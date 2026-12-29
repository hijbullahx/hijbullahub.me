from django.db import migrations


def migrate_project_status_and_is_live(apps, schema_editor):
    Project = apps.get_model("projects", "Project")
    for project in Project.objects.all():
        changed = []
        if project.status == "research":
            project.status = "completed"
            changed.append("status")
        if project.live_link and not project.is_live:
            project.is_live = True
            changed.append("is_live")
        if changed:
            project.save(update_fields=changed)


class Migration(migrations.Migration):

    dependencies = [
        ("projects", "0006_project_is_live_project_outcome_project_role_and_more"),
    ]

    operations = [
        migrations.RunPython(migrate_project_status_and_is_live, migrations.RunPython.noop),
    ]

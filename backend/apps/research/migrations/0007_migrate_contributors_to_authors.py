from django.db import migrations


def migrate_contributors_to_authors(apps, schema_editor):
    Research = apps.get_model("research", "Research")
    for item in Research.objects.all():
        if not (item.authors or "").strip() and (item.contributors or "").strip():
            names = [part.strip() for part in item.contributors.split(",") if part.strip()]
            if names:
                item.authors = "\n".join(names)
                item.save(update_fields=["authors"])


class Migration(migrations.Migration):

    dependencies = [
        ("research", "0006_research_authors_alter_research_contributors"),
    ]

    operations = [
        migrations.RunPython(migrate_contributors_to_authors, migrations.RunPython.noop),
    ]

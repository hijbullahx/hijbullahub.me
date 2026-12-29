from django.db import migrations


def seed_defaults(apps, schema_editor):
    from apps.core.site_content import seed_all_site_content

    seed_all_site_content(apps_registry=apps)


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0003_emailtemplate_highlight_homesection_inquirytype_and_more"),
        ("site_settings", "0009_sitesetting_accent_custom_hex_and_more"),
    ]

    operations = [
        migrations.RunPython(seed_defaults, migrations.RunPython.noop),
    ]

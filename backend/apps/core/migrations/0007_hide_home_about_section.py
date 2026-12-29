from django.db import migrations


def hide_about_section(apps, schema_editor):
    HomeSection = apps.get_model("core", "HomeSection")
    HomeSection.objects.filter(key="about").update(is_visible=False)


def show_about_section(apps, schema_editor):
    HomeSection = apps.get_model("core", "HomeSection")
    HomeSection.objects.filter(key="about").update(is_visible=True)


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0006_alter_homesection_key_alter_pagecontent_key"),
    ]

    operations = [
        migrations.RunPython(hide_about_section, show_about_section),
    ]

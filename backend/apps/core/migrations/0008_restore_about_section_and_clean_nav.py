from django.db import migrations


def restore_about_and_clean_nav(apps, schema_editor):
    HomeSection = apps.get_model("core", "HomeSection")
    NavItem = apps.get_model("core", "NavItem")

    # Keep the Home page About / Background & research focus section visible
    HomeSection.objects.filter(key="about").update(is_visible=True)

    # Remove the redundant 'About' button from the header navigation
    NavItem.objects.filter(key="about").delete()

    # Ensure 'Updates' nav item exists and navbar order is clean
    NavItem.objects.get_or_create(
        key="updates",
        defaults={
            "label": "Updates",
            "url_name": "updates",
            "url": "",
            "display_order": 2,
            "is_visible": True,
        },
    )
    order_map = {
        "projects": 0,
        "research": 1,
        "updates": 2,
        "cv": 3,
        "contact": 4,
    }
    for key, order in order_map.items():
        NavItem.objects.filter(key=key).update(display_order=order)


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0007_hide_home_about_section"),
    ]

    operations = [
        migrations.RunPython(restore_about_and_clean_nav, noop_reverse),
    ]

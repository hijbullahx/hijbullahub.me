from django.core.management.base import BaseCommand

from apps.core.site_content import seed_all_site_content


class Command(BaseCommand):
    help = "Idempotently seed default site customization content (never overwrites admin edits)."

    def handle(self, *args, **options):
        counts = seed_all_site_content()
        summary = ", ".join(f"{k}={v}" for k, v in counts.items())
        self.stdout.write(self.style.SUCCESS(f"Seeded site content defaults ({summary})."))

from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.core"

    def ready(self):
        from django.db.models.signals import post_delete, post_save
        from apps.core.site_content import invalidate_site_content_cache
        from apps.core.models import (
            EmailTemplate,
            Highlight,
            HomeSection,
            InquiryType,
            NavItem,
            NewsItem,
            PageContent,
            SiteText,
        )
        from apps.contact.models import ContactProfile
        from apps.hero.models import Hero
        from apps.site_settings.models import SiteSetting

        watched_models = (
            SiteSetting,
            Hero,
            ContactProfile,
            SiteText,
            PageContent,
            HomeSection,
            NavItem,
            NewsItem,
            Highlight,
            InquiryType,
            EmailTemplate,
        )
        for model_cls in watched_models:
            post_save.connect(
                invalidate_site_content_cache,
                sender=model_cls,
                dispatch_uid=f"invalidate_site_content_save_{model_cls.__name__}",
            )
            post_delete.connect(
                invalidate_site_content_cache,
                sender=model_cls,
                dispatch_uid=f"invalidate_site_content_delete_{model_cls.__name__}",
            )

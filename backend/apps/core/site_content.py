"""
Cached site-content loader, seeding helpers, and reset-to-default utilities (§6A).
"""
from django.core.cache import cache

from apps.core.colors import resolve_accent_tokens
from apps.core.defaults import (
    EMAIL_TEMPLATE_DEFAULTS,
    HIGHLIGHT_DEFAULTS,
    HOME_SECTION_DEFAULTS,
    INQUIRY_TYPE_DEFAULTS,
    NAV_ITEM_DEFAULTS,
    PAGE_CONTENT_DEFAULTS,
    SITE_SETTING_DEFAULTS,
    SITE_TEXT_DEFAULTS,
)

SITE_CONTENT_CACHE_KEY = "site_content_bundle_v1"
SITE_CONTENT_CACHE_TTL = 300  # 5 minutes, invalidated immediately on save/delete


def invalidate_site_content_cache(*args, **kwargs):
    cache.delete(SITE_CONTENT_CACHE_KEY)


def get_site_content_bundle() -> dict:
    """
    Returns cached site customization bundle (at most 1 cache hit per request).
    Automatically cleared via post_save/post_delete signals when any editable content changes.
    """
    cached = cache.get(SITE_CONTENT_CACHE_KEY)
    if cached is not None:
        return cached

    from apps.contact.models import ContactProfile, get_active_primary_email
    from apps.core.models import (
        EmailTemplate,
        Highlight,
        HomeSection,
        InquiryType,
        NavItem,
        PageContent,
        SiteText,
    )
    from apps.hero.models import Hero
    from apps.site_settings.models import SiteSetting

    hero = Hero.objects.filter(is_active=True).first()
    site_setting = SiteSetting.objects.first()
    active_channels = list(ContactProfile.objects.filter(is_active=True).order_by("display_order", "created_at"))
    primary_email = get_active_primary_email()

    site_texts = dict(SITE_TEXT_DEFAULTS)
    for key, value in SiteText.objects.values_list("key", "value"):
        if value and value.strip():
            site_texts[key] = value

    pages = {p.key: p for p in PageContent.objects.all()}
    home_sections = list(HomeSection.objects.all().order_by("display_order", "id"))
    nav_items = list(NavItem.objects.filter(is_visible=True).order_by("display_order", "id"))
    highlights = list(Highlight.objects.filter(is_visible=True).order_by("display_order", "id"))
    inquiry_types = list(InquiryType.objects.filter(is_active=True).order_by("display_order", "id"))
    email_templates = {t.key: t for t in EmailTemplate.objects.all()}

    accent_tokens = resolve_accent_tokens(site_setting)
    default_theme = (getattr(site_setting, "default_theme", None) or "system").strip().lower()
    if default_theme not in ("system", "light", "dark"):
        default_theme = "system"

    favicon_url = None
    if site_setting and getattr(site_setting, "favicon_image", None):
        favicon_url = site_setting.favicon_image.url
    elif hero and hero.profile_image:
        favicon_url = "/favicon.png"

    bundle = {
        "global_hero": hero,
        "global_site_setting": site_setting,
        "global_active_channels": active_channels,
        "global_primary_email": primary_email,
        "primary_email": primary_email,
        "dynamic_favicon_url": favicon_url,
        "site_texts": site_texts,
        "site_pages": pages,
        "site_home_sections": home_sections,
        "global_nav_items": nav_items,
        "site_highlights": highlights,
        "site_inquiry_types": inquiry_types,
        "site_email_templates": email_templates,
        "site_accent_tokens": accent_tokens,
        "site_default_theme": default_theme,
    }
    cache.set(SITE_CONTENT_CACHE_KEY, bundle, timeout=SITE_CONTENT_CACHE_TTL)
    return bundle


def get_site_text(key: str) -> str:
    """Runtime helper for `{% site_text %}` with guaranteed fallback to defaults.py."""
    bundle = get_site_content_bundle()
    val = (bundle.get("site_texts") or {}).get(key, "")
    if val and str(val).strip():
        return val
    return SITE_TEXT_DEFAULTS.get(key, "")


def seed_all_site_content(apps_registry=None) -> dict:
    """
    Idempotently seeds default customization rows using get_or_create.
    Never overwrites existing admin-edited values.
    Works both from `manage.py seed_site_content` and inside Django data migrations.
    """
    if apps_registry is not None:
        SiteSetting = apps_registry.get_model("site_settings", "SiteSetting")
        SiteText = apps_registry.get_model("core", "SiteText")
        PageContent = apps_registry.get_model("core", "PageContent")
        HomeSection = apps_registry.get_model("core", "HomeSection")
        NavItem = apps_registry.get_model("core", "NavItem")
        Highlight = apps_registry.get_model("core", "Highlight")
        InquiryType = apps_registry.get_model("core", "InquiryType")
        EmailTemplate = apps_registry.get_model("core", "EmailTemplate")
    else:
        from apps.core.models import (
            EmailTemplate,
            Highlight,
            HomeSection,
            InquiryType,
            NavItem,
            PageContent,
            SiteText,
        )
        from apps.site_settings.models import SiteSetting

    created_counts = {
        "site_setting": 0,
        "site_texts": 0,
        "pages": 0,
        "home_sections": 0,
        "nav_items": 0,
        "highlights": 0,
        "inquiry_types": 0,
        "email_templates": 0,
    }

    if not SiteSetting.objects.exists():
        valid_fields = {f.name for f in SiteSetting._meta.get_fields() if getattr(f, "concrete", False)}
        filtered_defaults = {k: v for k, v in SITE_SETTING_DEFAULTS.items() if k in valid_fields}
        SiteSetting.objects.create(**filtered_defaults)
        created_counts["site_setting"] = 1

    for key, value in SITE_TEXT_DEFAULTS.items():
        _, created = SiteText.objects.get_or_create(key=key, defaults={"value": value})
        if created:
            created_counts["site_texts"] += 1

    for key, defaults in PAGE_CONTENT_DEFAULTS.items():
        _, created = PageContent.objects.get_or_create(key=key, defaults=defaults)
        if created:
            created_counts["pages"] += 1

    for item in HOME_SECTION_DEFAULTS:
        defaults = {k: v for k, v in item.items() if k != "key"}
        _, created = HomeSection.objects.get_or_create(key=item["key"], defaults=defaults)
        if created:
            created_counts["home_sections"] += 1

    for item in NAV_ITEM_DEFAULTS:
        defaults = {k: v for k, v in item.items() if k != "key"}
        _, created = NavItem.objects.get_or_create(key=item["key"], defaults=defaults)
        if created:
            created_counts["nav_items"] += 1

    if not Highlight.objects.exists():
        for item in HIGHLIGHT_DEFAULTS:
            Highlight.objects.create(**item)
            created_counts["highlights"] += 1

    for item in INQUIRY_TYPE_DEFAULTS:
        defaults = {k: v for k, v in item.items() if k != "key"}
        _, created = InquiryType.objects.get_or_create(key=item["key"], defaults=defaults)
        if created:
            created_counts["inquiry_types"] += 1

    for key, defaults in EMAIL_TEMPLATE_DEFAULTS.items():
        _, created = EmailTemplate.objects.get_or_create(key=key, defaults=defaults)
        if created:
            created_counts["email_templates"] += 1

    invalidate_site_content_cache()
    return created_counts


def reset_group_to_defaults(group_name: str) -> None:
    """Restores a dashboard customization group back to defaults.py values (§6A.1)."""
    from apps.core.models import (
        EmailTemplate,
        Highlight,
        HomeSection,
        InquiryType,
        NavItem,
        PageContent,
        SiteText,
    )
    from apps.site_settings.models import SiteSetting

    if group_name == "appearance":
        setting = SiteSetting.objects.first() or SiteSetting()
        for field in (
            "brand_text",
            "short_brand_text",
            "default_theme",
            "accent_preset",
            "accent_custom_hex",
            "header_cta_label",
            "header_cta_url",
            "footer_text",
            "privacy_note",
        ):
            setattr(setting, field, SITE_SETTING_DEFAULTS[field])
        setting.save()
    elif group_name == "identity":
        setting = SiteSetting.objects.first() or SiteSetting()
        for field in ("site_title", "job_title", "subtitle", "summary", "availability", "location", "meta_description"):
            setattr(setting, field, SITE_SETTING_DEFAULTS[field])
        setting.save()
    elif group_name == "pages":
        for key, defaults in PAGE_CONTENT_DEFAULTS.items():
            PageContent.objects.update_or_create(key=key, defaults=defaults)
    elif group_name == "home_sections":
        for item in HOME_SECTION_DEFAULTS:
            defaults = {k: v for k, v in item.items() if k != "key"}
            HomeSection.objects.update_or_create(key=item["key"], defaults=defaults)
    elif group_name == "nav":
        for item in NAV_ITEM_DEFAULTS:
            defaults = {k: v for k, v in item.items() if k != "key"}
            NavItem.objects.update_or_create(key=item["key"], defaults=defaults)
    elif group_name == "highlights":
        Highlight.objects.all().delete()
        for item in HIGHLIGHT_DEFAULTS:
            Highlight.objects.create(**item)
    elif group_name == "inquiry_types":
        for item in INQUIRY_TYPE_DEFAULTS:
            defaults = {k: v for k, v in item.items() if k != "key"}
            InquiryType.objects.update_or_create(key=item["key"], defaults=defaults)
    elif group_name == "emails":
        for key, defaults in EMAIL_TEMPLATE_DEFAULTS.items():
            EmailTemplate.objects.update_or_create(key=key, defaults=defaults)
    elif group_name == "site_texts":
        for key, value in SITE_TEXT_DEFAULTS.items():
            SiteText.objects.update_or_create(key=key, defaults={"value": value})
    else:
        raise ValueError(f"Unknown default group: {group_name}")

    invalidate_site_content_cache()

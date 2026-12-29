from apps.core.site_content import get_site_content_bundle


def global_site_context(request):
    """
    Provides cached site customization bundle (identity, appearance, nav, texts,
    active channels, accent tokens, favicon) to all templates with instant signal invalidation.
    """
    return get_site_content_bundle()

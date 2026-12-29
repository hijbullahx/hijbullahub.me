from django import template

from apps.core.site_content import get_site_text

register = template.Library()


@register.simple_tag
def site_text(key: str) -> str:
    """
    Renders an editable text value from the database, falling back to defaults.py
    whenever the row is blank or missing.
    Usage: {% load site_content %}{% site_text "contact.reply_note" %}
    """
    return get_site_text(key)

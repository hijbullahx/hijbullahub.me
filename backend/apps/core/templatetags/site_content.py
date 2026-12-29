from django import template
from django.utils.html import escape, format_html
from django.utils.safestring import mark_safe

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


@register.filter
def format_authors(authors_list):
    """
    Formats an ordered list of author names, safely HTML-escaping every name and
    bolding the site owner's name ('Hijbullah') in place.
    """
    if not authors_list:
        return ""
    rendered = []
    for raw_name in authors_list:
        name = str(raw_name).strip()
        if not name:
            continue
        if "hijbullah" in name.lower():
            rendered.append(str(format_html('<strong class="font-semibold text-text">{}</strong>', name)))
        else:
            rendered.append(str(escape(name)))
    return mark_safe(", ".join(rendered))

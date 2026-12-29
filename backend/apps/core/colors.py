"""
WCAG AA colour contrast utilities and accent token resolution (REDESIGN_PLAN.md §6A.3).
"""
import re
from django.core.exceptions import ValidationError

from apps.core.defaults import ACCENT_PRESETS

HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")

LIGHT_BACKGROUNDS = ("#FFFFFF", "#F8FAFC")
DARK_BACKGROUNDS = ("#0C0E10", "#14171A")
WCAG_AA_MIN_RATIO = 4.5


def relative_luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    channels = [int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast_ratio(hex_a: str, hex_b: str) -> float:
    l1 = relative_luminance(hex_a)
    l2 = relative_luminance(hex_b)
    lighter, darker = max(l1, l2), min(l1, l2)
    return (lighter + 0.05) / (darker + 0.05)


def pick_accessible_fg(bg_hex: str) -> str:
    white_ratio = contrast_ratio("#FFFFFF", bg_hex)
    dark_ratio = contrast_ratio("#0C0E10", bg_hex)
    return "#FFFFFF" if white_ratio >= dark_ratio else "#0C0E10"


def validate_accent_hex(value: str) -> None:
    """
    Validates a custom accent hex colour against WCAG AA (4.5:1) on both light and
    dark theme backgrounds so dashboard customization cannot break readability.
    """
    raw = (value or "").strip()
    if not raw:
        return
    if not HEX_COLOR_RE.match(raw):
        raise ValidationError("Enter a valid 6-digit hex colour such as #0F766E.")

    for bg in LIGHT_BACKGROUNDS:
        ratio = contrast_ratio(raw, bg)
        if ratio < WCAG_AA_MIN_RATIO:
            raise ValidationError(
                f"Colour {raw} fails WCAG AA contrast on light surface {bg} "
                f"({ratio:.2f}:1 < {WCAG_AA_MIN_RATIO}:1). Pick a darker shade or use a preset."
            )

    for bg in DARK_BACKGROUNDS:
        ratio = contrast_ratio(raw, bg)
        if ratio < WCAG_AA_MIN_RATIO:
            raise ValidationError(
                f"Colour {raw} fails WCAG AA contrast on dark surface {bg} "
                f"({ratio:.2f}:1 < {WCAG_AA_MIN_RATIO}:1). Pick a brighter shade or use a preset."
            )


def hex_to_rgb_triplet(hex_color: str) -> str:
    """Converts '#0F766E' -> '15 118 110' for Tailwind rgb(var(--accent-rgb) / <alpha-value>)."""
    h = (hex_color or "#0F766E").lstrip("#")
    if len(h) != 6:
        return "15 118 110"
    return f"{int(h[0:2], 16)} {int(h[2:4], 16)} {int(h[4:6], 16)}"


def resolve_accent_tokens(site_setting=None) -> dict:
    """Returns light/dark accent hex and RGB triplet tokens for CSS variable injection."""
    if site_setting is not None:
        custom = (getattr(site_setting, "accent_custom_hex", "") or "").strip()
        if custom and HEX_COLOR_RE.match(custom):
            fg = pick_accessible_fg(custom)
            return {
                "light": custom,
                "light_rgb": hex_to_rgb_triplet(custom),
                "light_fg": fg,
                "light_fg_rgb": hex_to_rgb_triplet(fg),
                "dark": custom,
                "dark_rgb": hex_to_rgb_triplet(custom),
                "dark_fg": fg,
                "dark_fg_rgb": hex_to_rgb_triplet(fg),
                "is_custom": True,
            }
        preset_key = (getattr(site_setting, "accent_preset", "") or "teal").strip().lower()
    else:
        preset_key = "teal"

    preset = ACCENT_PRESETS.get(preset_key, ACCENT_PRESETS["teal"])
    return {
        "light": preset["light"],
        "light_rgb": hex_to_rgb_triplet(preset["light"]),
        "light_fg": preset["light_fg"],
        "light_fg_rgb": hex_to_rgb_triplet(preset["light_fg"]),
        "dark": preset["dark"],
        "dark_rgb": hex_to_rgb_triplet(preset["dark"]),
        "dark_fg": preset["dark_fg"],
        "dark_fg_rgb": hex_to_rgb_triplet(preset["dark_fg"]),
        "is_custom": preset_key != "teal",
    }

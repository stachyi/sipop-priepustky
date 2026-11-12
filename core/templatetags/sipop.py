from django import template
from django.utils import timezone
from django.utils.html import format_html

from attendance.models import StatusEvent

register = template.Library()


@register.filter
def status_label(value: str):
    """'home' → 'Doma'."""
    try:
        return StatusEvent.Status(value).label
    except ValueError:
        return value


@register.filter
def get_item(mapping: dict, key):
    """Hodnota zo slovníka podľa kľúča: {{ counts|get_item:'home' }}."""
    return mapping.get(key, "")


@register.filter
def relday(value) -> str:
    """Dátum ako „Dnes“, „Včera“, „Zajtra“, inak „15. 10.“ (pre dátum aj dátum a čas)."""
    if value is None:
        return ""
    day = timezone.localtime(value).date() if hasattr(value, "hour") else value
    delta = (day - timezone.localdate()).days
    return {0: "Dnes", -1: "Včera", 1: "Zajtra"}.get(delta, f"{day.day}. {day.month}.")


@register.simple_tag
def icon(name: str, extra: str = ""):
    """SVG ikona zo sady v partials/_icons.html: {% icon "home" %}."""
    return format_html(
        '<svg class="i {}" viewBox="0 0 24 24" aria-hidden="true"><use href="#i-{}"></use></svg>',
        extra,
        name,
    )


@register.filter
def initials(person) -> str:
    """Iniciály z mena: „Baláž Adam“ → „AB“ (pre User aj Student)."""
    user = getattr(person, "user", person)
    first = (getattr(user, "first_name", "") or " ")[0]
    last = (getattr(user, "last_name", "") or " ")[0]
    return f"{first}{last}".strip().upper() or "?"


@register.filter
def tone(pk) -> str:
    """Stabilná farba avatara podľa ID (c1–c5), aby mal každý žiak vždy rovnakú."""
    try:
        return f"c{int(pk) % 5 + 1}"
    except (TypeError, ValueError):
        return "c1"

from django import template
from django.utils import timezone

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

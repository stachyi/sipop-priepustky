from django import template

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

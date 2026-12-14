from django import template

register = template.Library()

STATUS_CLASS = {
    "Pending": "pending",
    "Needs Additional Requirements": "needs",
    "To Pay": "topay",
    "Processing": "processing",
    "Ready for Release": "ready",
    "Released": "released",
    "Cancelled": "cancelled",
}


@register.filter
def status_class(value):
    return STATUS_CLASS.get(value, "pending")


@register.inclusion_tag("partials/status_chip.html")
def status_chip(status):
    """Usage: {% status_chip request.status %}  (one chip component for every screen)"""
    return {"status": status, "cls": STATUS_CLASS.get(status, "pending")}


@register.simple_tag(takes_context=True)
def active(context, prefix):
    """Adds 'active' to a nav link when the current path starts with prefix."""
    return "active" if context["request"].path.startswith(prefix) else ""


@register.filter
def get_item(d, key):
    """{{ counts|get_item:"To Pay" }}"""
    return d.get(key, 0)


@register.filter
def initial(name):
    return (name or "?")[:1].upper()


@register.filter
def in_list(value, items):
    return value in (items or [])

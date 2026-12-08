from django import template

register = template.Library()


@register.filter
def bs(field):
    """Render a form field with the right Bootstrap class for its widget type."""
    name = field.field.widget.__class__.__name__
    if name == "CheckboxInput":
        cls = "form-check-input"
    elif name in ("Select", "SelectMultiple"):
        cls = "form-select"
    elif name == "RadioSelect":
        return field.as_widget()
    elif name == "HiddenInput":
        return field.as_widget()
    else:
        cls = "form-control"
    if field.errors:
        cls += " is-invalid"
    return field.as_widget(attrs={"class": cls})


@register.filter
def status_badge(status):
    return {"pending": "secondary", "in_progress": "primary", "resolved": "success", "rejected": "danger"}.get(status, "secondary")


@register.filter
def sentiment_badge(s):
    return {"positive": "success", "negative": "danger", "neutral": "secondary"}.get(s, "light")


@register.filter
def priority_badge(p):
    return {"low": "secondary", "medium": "info", "high": "warning", "critical": "danger"}.get(p, "light")


@register.filter
def stars(n):
    """4 -> '★★★★☆' (plain text, so it is safe in templates)."""
    try:
        n = int(n)
    except (TypeError, ValueError):
        return ""
    return "\u2605" * n + "\u2606" * (5 - n)


@register.simple_tag(takes_context=True)
def active(context, prefix):
    """Return 'active' when the current URL path starts with prefix (for sidebar highlighting)."""
    return "active" if context["request"].path.startswith(prefix) else ""

from django import template
from django.forms import Select

register = template.Library()


@register.filter
def bootstrap_widget(field):
    """Add Bootstrap classes to the bound Django widget."""
    classes = [
        "form-select" if isinstance(field.field.widget, Select) else "form-control"
    ]
    if field.errors:
        classes.append("is-invalid")
    return field.as_widget(attrs={"class": " ".join(classes)})

import pytest

from applications.forms import JobApplicationForm
from applications.models import JobApplication


def test_form_exposes_only_editable_fields():
    form = JobApplicationForm()
    assert tuple(form.fields) == (
        "title",
        "company",
        "vacancy_url",
        "status",
        "salary",
        "notes",
        "applied_at",
        "interview_at",
        "follow_up_at",
    )
    assert {name for name, field in form.fields.items() if field.required} == {
        "title",
        "company",
        "status",
    }
    assert list(form.fields["status"].choices) == JobApplication.Status.choices
    assert form["applied_at"].field.widget.input_type == "date"
    assert form["follow_up_at"].field.widget.input_type == "date"
    assert form["interview_at"].field.widget.input_type == "datetime-local"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("title", ""),
        ("company", " "),
        ("status", ""),
        ("status", "unknown"),
        ("salary", "-1"),
        ("vacancy_url", "not a url"),
        ("vacancy_url", "ftp://example.org/job"),
        ("vacancy_url", "mailto:test@example.org"),
    ],
)
def test_invalid_values_are_reported_on_the_field(field, value):
    data = {"title": "Инженер", "company": "Маяк", "status": "saved"}
    form = JobApplicationForm({**data, field: value})
    assert not form.is_valid()
    assert field in form.errors


@pytest.mark.parametrize("scheme", ["http", "https"])
def test_accepts_web_urls_and_zero_salary(scheme):
    url = f"{scheme}://example.org/jobs/1"
    form = JobApplicationForm(
        {
            "title": "Инженер",
            "company": "Маяк",
            "status": "applied",
            "vacancy_url": url,
            "salary": 0,
        }
    )
    assert form.is_valid(), form.errors
    assert form.cleaned_data["vacancy_url"] == url
    assert form.cleaned_data["salary"] == 0

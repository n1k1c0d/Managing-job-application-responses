import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from applications.models import Application


@pytest.mark.django_db
def test_new_application_defaults():
    application = Application.objects.create(company="Орбита", position="Разработчик")
    application.refresh_from_db()

    assert application.status == Application.Status.APPLIED
    assert application.applied_on == timezone.localdate()
    assert str(application) == "Разработчик — Орбита"


@pytest.mark.parametrize(
    ("field", "value"),
    [("company", ""), ("position", ""), ("status", "unknown"), ("vacancy_url", "abc")],
)
def test_invalid_application_fields(field, value):
    application = Application(company="Орбита", position="Разработчик")
    setattr(application, field, value)

    with pytest.raises(ValidationError) as error:
        application.full_clean()
    assert field in error.value.message_dict

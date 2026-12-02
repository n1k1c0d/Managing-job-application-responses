from datetime import timedelta
from unittest.mock import patch

import pytest
from django.core.exceptions import ValidationError

from applications.models import JobApplication


@pytest.fixture
def owner(db, django_user_model):
    return django_user_model.objects.create_user(username="demo_owner")


def test_defaults_and_update(owner):
    application = owner.applications.create(title="Разработчик", company="Орбита")
    application.refresh_from_db()

    assert str(application) == "Разработчик — Орбита"
    assert application.status == JobApplication.Status.SAVED
    assert application.get_status_display() == "Сохранена"
    assert application.salary is None
    assert (
        application.applied_at
        is application.interview_at
        is application.follow_up_at
        is None
    )

    created = application.created_at
    later = application.updated_at + timedelta(hours=1)
    with patch("django.db.models.fields.timezone.now", return_value=later):
        application.status = JobApplication.Status.OFFER
        application.salary = 0
        application.full_clean()
        application.save()
    application.refresh_from_db()
    assert application.salary == 0
    assert application.get_status_display() == "Получен оффер"
    assert application.applied_at is None
    assert application.created_at == created
    assert application.updated_at == later


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("user", None),
        ("company", ""),
        ("title", ""),
        ("status", "unknown"),
        ("vacancy_url", "abc"),
        ("salary", -1),
    ],
)
def test_invalid_application_fields(owner, field, value):
    application = JobApplication(user=owner, company="Орбита", title="Разработчик")
    setattr(application, field, value)

    with pytest.raises(ValidationError) as error:
        application.full_clean()
    assert field in error.value.message_dict


def test_owner_ordering_and_cascade(owner, django_user_model):
    first, second, third = [
        owner.applications.create(title=title, company="Орбита")
        for title in ("Первая", "Вторая", "Третья")
    ]
    JobApplication.objects.filter(pk__in=[first.pk, second.pk]).update(
        created_at=third.created_at + timedelta(days=1)
    )
    other_owner = django_user_model.objects.create_user(username="demo_other")
    other = other_owner.applications.create(title="Дизайнер", company="Маяк")

    assert list(owner.applications.all()) == [second, first, third]
    owner.delete()
    assert list(JobApplication.objects.all()) == [other]

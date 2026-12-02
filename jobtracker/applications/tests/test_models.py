from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from django.core.exceptions import ValidationError

from applications.models import JobApplication


def test_user_is_saved(owner, django_user_model):
    assert django_user_model.objects.get(pk=owner.pk).username == "demo_owner"


def test_application_is_saved_with_details(owner):
    details = {
        "title": "Инженер",
        "company": "Маяк",
        "vacancy_url": "https://example.org/jobs/42",
        "status": JobApplication.Status.INTERVIEW,
        "salary": 170000,
        "notes": "Техническое собеседование",
        "applied_at": date(2026, 9, 1),
        "interview_at": datetime(2026, 9, 7, 9, tzinfo=timezone.utc),
        "follow_up_at": date(2026, 9, 8),
    }
    application = JobApplication.objects.create(user=owner, **details)

    saved = JobApplication.objects.values("user_id", *details).get(pk=application.pk)
    assert saved == {"user_id": owner.pk, **details}


def test_minimal_application_defaults(application):
    application.refresh_from_db()

    assert application.status == "saved"
    assert application.get_status_display() == "Сохранена"
    assert application.created_at is not None
    assert application.updated_at is not None
    assert application.salary is None
    assert application.applied_at is None
    assert application.interview_at is None
    assert application.follow_up_at is None


def test_application_string(application):
    assert str(application) == "Разработчик — Орбита"


def test_save_updates_timestamp_and_allows_zero_salary(application):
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


def test_filter_by_status(owner, application):
    offered = owner.applications.create(
        title="Аналитик", company="Маяк", status=JobApplication.Status.OFFER
    )

    assert list(JobApplication.objects.filter(status=JobApplication.Status.SAVED)) == [
        application
    ]
    assert list(JobApplication.objects.filter(status=JobApplication.Status.OFFER)) == [
        offered
    ]

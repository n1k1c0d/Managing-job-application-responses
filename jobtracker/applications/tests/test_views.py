from datetime import date, datetime, timezone

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone as django_timezone
from django.utils.html import escape

from applications.models import JobApplication


@pytest.fixture
def signed_client(client, owner):
    client.force_login(owner)
    return client


@pytest.fixture
def foreign_application(db, django_user_model):
    other = django_user_model.objects.create_user(username="other_candidate")
    return other.applications.create(title="Чужая вакансия", company="Маяк")


@pytest.fixture
def form_data():
    return {"title": "Разработчик Python", "company": "Орбита", "status": "saved"}


def test_list_is_ordered_and_private(
    signed_client, application, foreign_application, owner
):
    newest = owner.applications.create(title="Инженер", company="Вектор", salary=0)
    response = signed_client.get(
        reverse("applications:list"), {"user_id": foreign_application.user_id}
    )
    assert response.status_code == 200
    assert list(response.context["applications"]) == [newest, application]
    html = response.content.decode()
    assert foreign_application.title not in html
    assert "Не указана" in html and "0 ₽" in html
    for route in ("detail", "update", "delete"):
        assert reverse(f"applications:{route}", args=[application.pk]) in html


def test_empty_list(signed_client, foreign_application):
    response = signed_client.get(reverse("applications:list"))
    assert response.status_code == 200
    assert "У вас пока нет откликов" in response.content.decode()


def test_detail_escapes_notes_and_renders_optional_fields(signed_client, application):
    application.notes = "<strong>Обсудить условия</strong>"
    application.vacancy_url = "https://example.org/jobs/42"
    application.save()
    response = signed_client.get(application.get_absolute_url())
    assert response.status_code == 200
    html = response.content.decode()
    assert str(escape(application.notes)) in html and application.notes not in html
    assert f'href="{application.vacancy_url}"' in html
    assert "Не указана" in html and "Не назначено" in html
    assert application.title in html and application.company in html


def test_legacy_non_web_url_is_plain_text(signed_client, application):
    application.vacancy_url = "ftp://example.org/jobs/1"
    application.save()
    html = signed_client.get(application.get_absolute_url()).content.decode()
    assert application.vacancy_url in html
    assert f'href="{application.vacancy_url}"' not in html


def test_missing_detail_is_not_found(signed_client):
    assert (
        signed_client.get(reverse("applications:detail", args=[999])).status_code == 404
    )


def test_create_page(signed_client):
    response = signed_client.get(reverse("applications:create"))
    assert response.status_code == 200
    assert "user" not in response.context["form"].fields
    assert 'name="csrfmiddlewaretoken"' in response.content.decode()


def test_create_assigns_owner_despite_posted_user(
    signed_client, owner, foreign_application, form_data
):
    data = {
        **form_data,
        "user": foreign_application.user_id,
        "user_id": foreign_application.user_id,
        "vacancy_url": "https://example.org/jobs/7",
        "status": "applied",
        "salary": 123000,
        "notes": "Отправлено резюме",
        "applied_at": "2026-12-03",
        "follow_up_at": "2026-12-17",
    }
    response = signed_client.post(reverse("applications:create"), data, follow=True)
    created = JobApplication.objects.get(title=form_data["title"])
    assert created.user_id == owner.pk
    assert (created.status, created.salary, created.notes) == (
        "applied",
        123000,
        data["notes"],
    )
    assert created.vacancy_url == data["vacancy_url"]
    assert created.applied_at == date(2026, 12, 3) and created.follow_up_at == date(
        2026, 12, 17
    )
    assert response.redirect_chain == [(created.get_absolute_url(), 302)]
    assert "Отклик успешно создан" in response.content.decode()


def test_create_with_only_required_fields(signed_client, owner, form_data):
    signed_client.post(reverse("applications:create"), form_data)
    record = owner.applications.get()
    assert (
        record.applied_at is None
        and record.interview_at is None
        and record.follow_up_at is None
    )
    assert record.salary is None and record.notes == "" and record.vacancy_url == ""
    assert record.status == "saved"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("title", ""),
        ("company", ""),
        ("salary", "-1"),
        ("status", "unknown"),
        ("vacancy_url", "not a url"),
        ("vacancy_url", "ftp://example.org/job"),
    ],
)
def test_invalid_create_shows_field_error_without_saving(
    signed_client, owner, form_data, field, value
):
    response = signed_client.post(
        reverse("applications:create"), {**form_data, field: value}
    )
    assert response.status_code == 200
    error = response.context["form"].errors[field][0]
    assert str(escape(error)) in response.content.decode()
    assert "Отклик успешно создан" not in response.content.decode()
    assert not owner.applications.exists()


def test_update_prefills_fields_and_saves_local_time(
    signed_client, application, foreign_application, form_data
):
    application.interview_at = datetime(2026, 12, 4, 8, 15, 30, tzinfo=timezone.utc)
    application.save()
    application.refresh_from_db()
    previous_update = application.updated_at
    url = reverse("applications:update", args=[application.pk])
    with django_timezone.override("Europe/Moscow"):
        page = signed_client.get(url)
        assert page.status_code == 200
        assert page.context["form"]["title"].value() == application.title
        assert 'value="2026-12-04T11:15:30"' in page.content.decode()
        response = signed_client.post(
            url,
            {
                **form_data,
                "user": foreign_application.user_id,
                "user_id": foreign_application.user_id,
                "status": "interview",
                "salary": 150000,
                "interview_at": "2026-12-10T14:30",
            },
            follow=True,
        )
    saved = JobApplication.objects.get(pk=application.pk)
    assert saved.user_id == application.user_id and saved.updated_at > previous_update
    assert (
        saved.title == form_data["title"]
        and saved.salary == 150000
        and saved.status == "interview"
    )
    assert saved.interview_at == datetime(2026, 12, 10, 11, 30, tzinfo=timezone.utc)
    assert response.redirect_chain == [(saved.get_absolute_url(), 302)]
    assert "Отклик успешно обновлён" in response.content.decode()


def test_invalid_update_preserves_database_row(signed_client, application, form_data):
    row = JobApplication.objects.filter(pk=application.pk)
    before = row.values().get()
    response = signed_client.post(
        reverse("applications:update", args=[application.pk]),
        {**form_data, "salary": -5},
    )
    assert response.status_code == 200
    assert "salary" in response.context["form"].errors
    assert "Отклик успешно обновлён" not in response.content.decode()
    assert row.values().get() == before


@pytest.mark.parametrize(
    ("route", "method"),
    [
        ("detail", "get"),
        ("update", "get"),
        ("update", "post"),
        ("delete", "get"),
        ("delete", "post"),
    ],
)
def test_foreign_object_is_not_accessible(
    signed_client, foreign_application, form_data, route, method
):
    row = JobApplication.objects.filter(pk=foreign_application.pk)
    before = row.values().get()
    url = reverse(f"applications:{route}", args=[foreign_application.pk])
    response = getattr(signed_client, method)(url, form_data)
    assert response.status_code == 404
    assert row.values().get() == before


def test_delete_confirmation_and_post(signed_client, application, foreign_application):
    url = reverse("applications:delete", args=[application.pk])
    page = signed_client.get(url)
    assert page.status_code == 200
    assert (
        application.title in page.content.decode()
        and application.company in page.content.decode()
    )
    assert application.get_absolute_url() in page.content.decode()
    assert signed_client.delete(url).status_code == 405
    assert JobApplication.objects.filter(pk=application.pk).exists()

    response = signed_client.post(url, follow=True)
    assert response.redirect_chain == [(reverse("applications:list"), 302)]
    assert "Отклик успешно удалён" in response.content.decode()
    assert not JobApplication.objects.filter(pk=application.pk).exists()
    assert JobApplication.objects.filter(pk=foreign_application.pk).exists()


@pytest.mark.parametrize("route", ["create", "update", "delete"])
def test_post_requires_csrf(owner, application, form_data, route):
    browser = Client(enforce_csrf_checks=True)
    browser.force_login(owner)
    url = reverse(
        f"applications:{route}", args=[] if route == "create" else [application.pk]
    )
    before = list(owner.applications.values())
    page = browser.get(url)
    assert 'name="csrfmiddlewaretoken"' in page.content.decode()
    assert browser.post(url, form_data).status_code == 403
    assert list(owner.applications.values()) == before


@pytest.mark.parametrize(
    ("route", "method"),
    [
        ("list", "get"),
        ("detail", "get"),
        ("create", "get"),
        ("create", "post"),
        ("update", "get"),
        ("update", "post"),
        ("delete", "get"),
        ("delete", "post"),
    ],
)
def test_guest_redirects_to_login(client, route, method):
    url = reverse(
        f"applications:{route}", args=[] if route in ("list", "create") else [1]
    )
    response = getattr(client, method)(url)
    assert response.status_code == 302
    assert response.url == f"{reverse('accounts:login')}?next={url}"

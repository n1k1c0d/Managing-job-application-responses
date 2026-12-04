import pytest
from django.contrib import messages
from django.contrib.messages.storage.base import Message
from django.contrib.staticfiles import finders
from django.template.loader import render_to_string
from django.test import SimpleTestCase
from django.urls import reverse
from django.utils.html import escape

from applications.models import JobApplication


@pytest.fixture
def signed(client, owner):
    client.force_login(owner)
    return client


@pytest.mark.parametrize("route", ["accounts:login", "accounts:register"])
def test_guest_form_and_navigation(client, route):
    response = client.get(reverse(route))
    assert response.status_code == 200
    html = response.content.decode()
    for name in ("accounts:login", "accounts:register"):
        assert f'href="{reverse(name)}"' in html
    assert 'name="csrfmiddlewaretoken"' in html
    assert 'for="id_username"' in html and 'id="id_username"' in html
    assert 'name="username"' in html
    assert reverse("accounts:logout") not in html


def test_registration_includes_password_guidance(client):
    html = client.get(reverse("accounts:register")).content.decode()
    assert 'id="id_password1_helptext"' in html
    assert 'aria-describedby="id_password1_helptext"' in html


@pytest.mark.parametrize(
    ("route", "active_label"),
    [
        ("dashboard", "Обзор"),
        ("applications:list", "Мои отклики"),
        ("applications:create", "Добавить отклик"),
    ],
)
def test_signed_in_navigation(signed, route, active_label):
    html = signed.get(reverse(route)).content.decode()
    for name in ("dashboard", "applications:list", "applications:create"):
        assert f'href="{reverse(name)}"' in html
    assert f'aria-current="page" href="{reverse(route)}">{active_label}</a>' in html
    assert f'method="post" action="{reverse("accounts:logout")}"' in html
    assert 'name="csrfmiddlewaretoken"' in html


def test_dashboard_sections(signed, application):
    response = signed.get(reverse("dashboard"))
    assert response.status_code == 200
    html = response.content.decode()
    for section in (
        "Основные показатели",
        "Конверсия",
        "Распределение по статусам",
        "Последние отклики",
    ):
        assert section in html
    assert application.title in html and application.get_absolute_url() in html


def test_empty_list_and_empty_search_are_distinct(signed, owner):
    url = reverse("applications:list")
    assert "У вас пока нет откликов" in signed.get(url).content.decode()
    owner.applications.create(title="Аналитик", company="Орбита")
    filtered = signed.get(url, {"q": "Инженер"}).content.decode()
    assert "По заданным параметрам ничего не найдено" in filtered
    assert "У вас пока нет откликов" not in filtered


def test_list_and_detail_use_status_label_and_hide_other_owner(
    signed, application, django_user_model
):
    other = django_user_model.objects.create_user(username="ui_other")
    foreign = other.applications.create(title="Чужой дизайнер", company="Линия")
    for route in [
        reverse("dashboard"),
        reverse("applications:list"),
        application.get_absolute_url(),
    ]:
        html = signed.get(route).content.decode()
        assert application.title in html
        assert application.get_status_display() in html
        assert foreign.title not in html and foreign.get_absolute_url() not in html
    assert signed.get(foreign.get_absolute_url()).status_code == 404


def test_create_and_update_fields(signed, application):
    for url in [
        reverse("applications:create"),
        reverse("applications:update", args=[application.pk]),
    ]:
        html = signed.get(url).content.decode()
        for name in ("title", "company", "status", "interview_at", "salary"):
            assert f'for="id_{name}"' in html and f'id="id_{name}"' in html
        assert 'type="date"' in html and 'type="datetime-local"' in html
        assert 'name="csrfmiddlewaretoken"' in html
    assert f'value="{application.title}"' in html


def test_invalid_form_exposes_field_error(signed):
    response = signed.post(
        reverse("applications:create"), {"title": "", "company": "Орбита"}
    )
    assert response.status_code == 200
    html = response.content.decode()
    assert 'id="id_title_error"' in html and 'aria-invalid="true"' in html
    assert str(response.context["form"].errors["title"][0]) in html


def test_confirm_delete_preserves_record(signed, application):
    html = signed.get(
        reverse("applications:delete", args=[application.pk])
    ).content.decode()
    assert application.title in html and application.company in html
    assert (
        "без возможности восстановления" in html
        and 'name="csrfmiddlewaretoken"' in html
    )
    assert (
        "Отмена" in html and JobApplication.objects.filter(pk=application.pk).exists()
    )


def test_create_shows_success_and_escapes_notes(signed):
    notes = "<b>Уточнить график</b>"
    response = signed.post(
        reverse("applications:create"),
        {
            "title": "Инженер",
            "company": "Орбита",
            "status": JobApplication.Status.SAVED,
            "notes": notes,
        },
        follow=True,
    )
    html = response.content.decode()
    assert response.redirect_chain and "Отклик успешно создан" in html
    assert 'role="status"' in html and str(escape(notes)) in html and notes not in html


@pytest.mark.parametrize(
    ("level", "variant"),
    [
        (messages.SUCCESS, "success"),
        (messages.INFO, "info"),
        (messages.WARNING, "warning"),
        (messages.ERROR, "danger"),
    ],
)
def test_message_severity(level, variant):
    html = render_to_string(
        "includes/messages.html",
        {
            "messages": [Message(level, "Сообщение")],
            "DEFAULT_MESSAGE_LEVELS": messages.constants.DEFAULT_LEVELS,
        },
    )
    role = "alert" if level >= messages.WARNING else "status"
    SimpleTestCase().assertHTMLEqual(
        html, f'<div class="alert alert-{variant}" role="{role}">Сообщение</div>'
    )


def test_local_static_assets_are_available(client):
    html = client.get(reverse("accounts:login")).content.decode()
    for path in (
        "css/style.css",
        "vendor/bootstrap/bootstrap.min.css",
        "vendor/bootstrap/bootstrap.bundle.min.js",
    ):
        assert finders.find(path) and f'"/static/{path}"' in html
    assert finders.find("vendor/bootstrap/LICENSE")

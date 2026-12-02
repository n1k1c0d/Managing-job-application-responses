import pytest
from django.contrib.auth import SESSION_KEY
from django.test import Client
from django.urls import reverse

pytestmark = pytest.mark.django_db

USERNAME = "candidate_test"
PASSWORD = "Synthetic-passphrase-47!"


@pytest.fixture
def registration_data():
    return {"username": USERNAME, "password1": PASSWORD, "password2": PASSWORD}


@pytest.fixture
def candidate(django_user_model):
    return django_user_model.objects.create_user(username=USERNAME, password=PASSWORD)


@pytest.mark.parametrize(
    ("route", "fields"),
    [
        ("accounts:register", ("username", "password1", "password2")),
        ("accounts:login", ("username", "password")),
    ],
)
def test_guest_forms(client, route, fields):
    response = client.get(reverse(route))

    assert response.status_code == 200
    html = response.content.decode()
    for field in fields:
        assert f'name="{field}"' in html
    assert 'name="csrfmiddlewaretoken"' in html


def test_registration_creates_user_and_shows_message(
    client, django_user_model, registration_data
):
    response = client.post(reverse("accounts:register"), registration_data, follow=True)

    assert response.redirect_chain == [(reverse("accounts:login"), 302)]
    assert response.status_code == 200
    assert "Аккаунт создан" in response.content.decode()
    assert django_user_model.objects.filter(username=USERNAME).exists()
    assert SESSION_KEY not in client.session


def test_registered_password_is_hashed(client, django_user_model, registration_data):
    client.post(reverse("accounts:register"), registration_data)

    user = django_user_model.objects.get(username=USERNAME)
    assert user.password != PASSWORD
    assert user.check_password(PASSWORD)


def test_registration_grants_only_ordinary_access(
    client, django_user_model, registration_data
):
    client.post(
        reverse("accounts:register"),
        {**registration_data, "is_staff": True, "is_superuser": True},
    )

    user = django_user_model.objects.get(username=USERNAME)
    assert not user.is_staff and not user.is_superuser
    assert not user.get_all_permissions()


def test_duplicate_username_shows_error(
    client, candidate, registration_data, django_user_model
):
    response = client.post(reverse("accounts:register"), registration_data)

    assert response.status_code == 200
    form = response.context["form"]
    assert form.has_error("username", "unique")
    assert str(form.errors["username"][0]) in response.content.decode()
    assert django_user_model.objects.filter(username=candidate.username).count() == 1


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"password2": "different"}, "password_mismatch"),
        ({"password1": "123", "password2": "123"}, "password_too_short"),
    ],
)
def test_registration_rejects_invalid_password(
    client, django_user_model, registration_data, changes, code
):
    response = client.post(
        reverse("accounts:register"), {**registration_data, **changes}
    )

    assert response.status_code == 200
    form = response.context["form"]
    assert form.has_error("password2", code)
    assert str(form.errors["password2"][0]) in response.content.decode()
    assert not django_user_model.objects.filter(username=USERNAME).exists()


def test_login_starts_session(client, candidate):
    response = client.post(
        reverse("accounts:login"),
        {"username": candidate.username, "password": PASSWORD},
    )

    assert response.status_code == 302
    assert response.url == reverse("dashboard")
    assert client.session[SESSION_KEY] == str(candidate.pk)


def test_incorrect_password_leaves_guest_unauthenticated(client, candidate):
    response = client.post(
        reverse("accounts:login"),
        {"username": candidate.username, "password": "incorrect"},
    )

    assert response.status_code == 200
    form = response.context["form"]
    assert form.has_error("__all__", "invalid_login")
    assert str(form.non_field_errors()[0]) in response.content.decode()
    assert SESSION_KEY not in client.session


def test_guest_is_redirected_to_login(client):
    response = client.get(reverse("dashboard"))
    assert response.status_code == 302
    assert response.url == f"{reverse('accounts:login')}?next={reverse('dashboard')}"


def test_authenticated_dashboard_displays_username_and_logout(client, candidate):
    client.force_login(candidate)
    response = client.get(reverse("dashboard"))

    assert response.status_code == 200
    html = response.content.decode()
    assert f"Добро пожаловать, {candidate.username}!" in html
    assert f'action="{reverse("accounts:logout")}"' in html
    assert 'name="csrfmiddlewaretoken"' in html


def test_login_preserves_local_next_from_form(client, candidate):
    target = reverse("dashboard") + "?tab=welcome"
    login_url = reverse("accounts:login")
    form_page = client.get(login_url, {"next": target})
    assert f'name="next" value="{target}"' in form_page.content.decode()

    response = client.post(
        login_url,
        {"username": candidate.username, "password": PASSWORD, "next": target},
    )
    assert response.status_code == 302
    assert response.url == target


def test_login_uses_dashboard_for_external_next(client, candidate):
    response = client.post(
        reverse("accounts:login"),
        {
            "username": candidate.username,
            "password": PASSWORD,
            "next": "https://example.invalid/",
        },
    )
    assert response.status_code == 302
    assert response.url == reverse("dashboard")


def test_post_logout_closes_session_and_protects_dashboard(candidate):
    browser = Client(enforce_csrf_checks=True)
    browser.force_login(candidate)
    dashboard = browser.get(reverse("dashboard"))
    response = browser.post(
        reverse("accounts:logout"),
        {"csrfmiddlewaretoken": str(dashboard.context["csrf_token"])},
    )

    assert response.status_code == 302
    assert response.url == reverse("accounts:login")
    assert SESSION_KEY not in browser.session
    denied = browser.get(reverse("dashboard"))
    assert denied.status_code == 302
    assert denied.url == f"{reverse('accounts:login')}?next={reverse('dashboard')}"


def test_get_logout_keeps_session(client, candidate):
    client.force_login(candidate)
    assert client.get(reverse("accounts:logout")).status_code == 405
    assert client.session[SESSION_KEY] == str(candidate.pk)


@pytest.mark.parametrize(
    "route", ["accounts:register", "accounts:login", "accounts:logout"]
)
def test_post_without_csrf_token_is_forbidden(route, candidate):
    browser = Client(enforce_csrf_checks=True)
    if route == "accounts:logout":
        browser.force_login(candidate)
    browser.get(reverse("accounts:login"))

    assert browser.post(reverse(route)).status_code == 403
    if route == "accounts:logout":
        assert browser.session[SESSION_KEY] == str(candidate.pk)

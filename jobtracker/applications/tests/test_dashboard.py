from datetime import date, datetime, timedelta, timezone

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils.html import escape

from applications.models import JobApplication

Status = JobApplication.Status


@pytest.fixture
def other(django_user_model, db):
    user = django_user_model.objects.create_user(username="other_dashboard_owner")
    user.applications.create(title="Чужой оффер", company="Маяк", status=Status.OFFER)
    return user


@pytest.fixture
def dashboard(client, owner):
    client.force_login(owner)

    def visit(**params):
        response = client.get(reverse("dashboard"), params)
        assert response.status_code == 200
        return response

    return visit


def add_records(user, stages):
    return JobApplication.objects.bulk_create(
        [
            JobApplication(
                user=user, title=f"Вакансия {index}", company="Орбита", status=stage
            )
            for index, stage in enumerate(stages, start=1)
        ]
    )


@pytest.fixture
def sample(owner, other):
    add_records(
        owner,
        [Status.SAVED] * 10
        + [Status.APPLIED] * 9
        + [Status.INTERVIEW] * 5
        + [Status.OFFER] * 2
        + [Status.REJECTED] * 4,
    )


def test_guest_redirect(client):
    url = reverse("dashboard")
    response = client.get(url)
    assert response.status_code == 302
    assert response.url == f"{reverse('accounts:login')}?next={url}"


def test_empty_dashboard(dashboard, other):
    response = dashboard()
    context = response.context
    assert context["stats"] == {
        "total": 0,
        "submitted_total": 0,
        **dict.fromkeys(Status.values, 0),
    }
    assert context["interview_percentage"] == context["offer_conversion"] == 0
    assert [row["status"] for row in context["status_distribution"]] == Status.values
    assert all(
        row["count"] == row["percentage"] == 0 for row in context["status_distribution"]
    )
    assert list(context["recent_applications"]) == []
    html = response.content.decode()
    assert "У вас пока нет откликов" in html and "Чужой оффер" not in html
    assert (
        reverse("applications:create") in html and reverse("applications:list") in html
    )


def test_dashboard_totals_and_conversion(dashboard, sample):
    context = dashboard().context
    assert context["stats"] == {
        "total": 30,
        "saved": 10,
        "applied": 9,
        "interview": 5,
        "offer": 2,
        "rejected": 4,
        "submitted_total": 20,
    }
    assert sum(context["stats"][stage] for stage in Status) == context["stats"]["total"]
    assert context["interview_percentage"] == 25
    assert context["offer_conversion"] == 10


def test_distribution_uses_total_and_model_labels(dashboard, sample):
    response = dashboard()
    expected = [(10, 33.3), (9, 30), (5, 16.7), (2, 6.7), (4, 13.3)]
    assert response.context["status_distribution"] == [
        {"status": stage.value, "label": stage.label, "count": count, "percentage": pct}
        for stage, (count, pct) in zip(Status, expected, strict=True)
    ]
    html = response.content.decode()
    assert 'aria-valuenow="33.3"' in html and "33,3%" in html
    assert html.count('role="progressbar"') == len(Status)


def test_submission_uses_status_even_without_application_date(dashboard, owner):
    saved = owner.applications.create(
        title="В планах", company="Вектор", applied_at=date(2026, 1, 1)
    )
    response = dashboard()
    assert response.context["stats"]["submitted_total"] == 0
    assert (
        response.context["interview_percentage"]
        == response.context["offer_conversion"]
        == 0
    )
    saved.status = Status.INTERVIEW
    saved.applied_at = None
    saved.save()
    context = dashboard().context
    assert context["stats"]["submitted_total"] == 1
    assert context["interview_percentage"] == 100
    assert context["offer_conversion"] == 0


def test_rounding_and_zero_statuses(dashboard, owner):
    add_records(owner, [Status.INTERVIEW, Status.OFFER, Status.REJECTED])
    response = dashboard()
    assert (
        response.context["interview_percentage"]
        == response.context["offer_conversion"]
        == 33.3
    )
    distribution = response.context["status_distribution"]
    assert [
        (r["status"], r["count"]) for r in distribution if r["percentage"] == 0
    ] == [(Status.SAVED, 0), (Status.APPLIED, 0)]
    assert response.content.decode().count("33,3%") == 5


@pytest.mark.parametrize("size", [1, 4, 5, 8])
def test_recent_uses_creation_time_then_id(dashboard, owner, other, size):
    records = add_records(owner, [Status.APPLIED] * size)
    # The first ID is newest. All other dates tie, so their IDs decide the order.
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    owner.applications.update(created_at=base)
    owner.applications.filter(pk=records[0].pk).update(
        created_at=base + timedelta(days=1)
    )
    expected = ([records[0]] + list(reversed(records[1:])))[:5]
    response = dashboard(user_id=other.pk)
    assert list(response.context["recent_applications"]) == expected
    assert response.context["stats"]["total"] == size
    html = response.content.decode()
    assert "Чужой оффер" not in html
    assert html.count("<tr>") == len(expected) + 1
    for row in expected:
        assert row.get_absolute_url() in html


def test_recent_values_and_html_escaping(owner, dashboard):
    record = owner.applications.create(
        title="<b>Инженер</b>", company="<i>Орбита</i>", status=Status.SAVED, salary=0
    )
    owner.applications.create(title="Аналитик", company="Вектор")
    html = dashboard().content.decode()
    for value in (record.title, record.company):
        assert str(escape(value)) in html and value not in html
    assert "0 ₽" in html and "Не указана" in html
    assert record.get_status_display() in html
    assert "Дата создания" in html


def test_superuser_dashboard_is_private(client, django_user_model, other):
    admin = django_user_model.objects.create_superuser(username="dashboard_admin")
    admin.applications.create(
        title="Личный отклик", company="Альфа", status=Status.REJECTED
    )
    client.force_login(admin)
    response = client.get(reverse("dashboard"), {"user_id": other.pk})
    assert (
        response.context["stats"]["total"] == response.context["stats"]["rejected"] == 1
    )
    assert response.context["stats"]["offer"] == 0
    assert [r.title for r in response.context["recent_applications"]] == [
        "Личный отклик"
    ]
    assert "Чужой оффер" not in response.content.decode()


def test_dashboard_reflects_edit_and_delete(dashboard, client, application):
    assert dashboard().context["stats"]["saved"] == 1
    client.post(
        reverse("applications:update", args=[application.pk]),
        {
            "title": application.title,
            "company": application.company,
            "status": Status.INTERVIEW,
        },
    )
    changed = dashboard().context
    assert changed["stats"]["saved"] == 0
    assert changed["stats"]["interview"] == changed["stats"]["submitted_total"] == 1
    assert changed["interview_percentage"] == 100
    client.post(reverse("applications:delete", args=[application.pk]))
    empty = dashboard().context
    assert empty["stats"]["total"] == empty["stats"]["submitted_total"] == 0
    assert empty["interview_percentage"] == 0 and not empty["recent_applications"]


def test_get_preserves_records(dashboard, sample, other):
    rows = JobApplication.objects.order_by("pk").values()
    before = list(rows)
    dashboard(user_id=other.pk, status="offer")
    assert list(rows.all()) == before


@pytest.mark.parametrize("size", [0, 30])
def test_render_uses_five_business_queries(dashboard, owner, size):
    add_records(owner, [Status.INTERVIEW] * size)
    owner.applications.update(follow_up_at=date(2000, 1, 1))
    with CaptureQueriesContext(connection) as captured:
        dashboard()
    sql = [entry["sql"].upper() for entry in captured]
    table = JobApplication._meta.db_table.upper()
    business = [statement for statement in sql if table in statement]
    assert len(business) == 5
    (aggregate,) = [query for query in business if "COUNT(" in query]
    (recent,) = [query for query in business if "LIMIT 5" in query]
    assert "COUNT(" in aggregate and aggregate.count("FILTER (WHERE") == len(Status)
    assert "LIMIT 5" in recent and "ORDER BY" in recent
    system = [statement for statement in sql if table not in statement]
    assert len(system) == 2
    assert any("DJANGO_SESSION" in statement for statement in system)
    assert any("AUTH_USER" in statement for statement in system)

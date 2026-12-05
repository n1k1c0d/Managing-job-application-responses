import codecs
import csv
from datetime import UTC, date, datetime
from io import StringIO
from unittest.mock import patch

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from applications.models import JobApplication

HEADERS = [
    "Название вакансии",
    "Компания",
    "Статус",
    "Зарплата, RUB",
    "Дата отклика",
    "Дата собеседования",
    "Дата повторного контакта",
    "Ссылка на вакансию",
]


def rows(response):
    assert response.status_code == 200
    assert response.content.startswith(codecs.BOM_UTF8)
    source = StringIO(response.content.decode("utf-8-sig"), newline="")
    parsed = list(csv.reader(source, delimiter=";", strict=True))
    assert parsed[0] == HEADERS
    assert all(len(row) == len(HEADERS) for row in parsed)
    return parsed[1:]


@pytest.fixture
def signed(client, owner):
    client.force_login(owner)
    return client


@pytest.fixture
def other_record(django_user_model, db):
    other = django_user_model.objects.create_user(username="other_csv_owner")
    return other.applications.create(title="Чужой отклик", company="Вектор")


def test_guest_redirects_to_login(client):
    path = reverse("applications:export")
    response = client.get(path)
    assert response.status_code == 302
    assert response.url == f"{reverse('accounts:login')}?next={path}"
    assert "Content-Disposition" not in response


def test_response_headers_and_local_filename(signed):
    instant = datetime(2026, 12, 4, 21, 20, tzinfo=UTC)
    with (
        timezone.override("Europe/Moscow"),
        patch("django.utils.timezone.now", return_value=instant),
    ):
        response = signed.get(reverse("applications:export"), {"filename": "other.csv"})
    assert response["Content-Type"] == "text/csv; charset=utf-8"
    assert (
        response["Content-Disposition"]
        == 'attachment; filename="jobtracker_applications_2026-12-05.csv"'
    )
    assert {"private", "no-store"} <= set(response["Cache-Control"].split(", "))
    assert rows(response) == []


def test_exact_cells_quoting_and_timezone(signed, owner, other_record):
    title = 'Разработчик; "Данные"'
    company = "Первая строка\r\nВторая строка"
    owner.applications.create(
        title=title,
        company=company,
        status=JobApplication.Status.INTERVIEW,
        salary=150000,
        applied_at=date(2026, 12, 1),
        interview_at=datetime(2026, 12, 4, 21, 30, 55, tzinfo=UTC),
        follow_up_at=date(2026, 12, 8),
        vacancy_url="https://example.org/jobs/42",
        notes="Личная заметка",
    )
    response = signed.get(reverse("applications:export"))
    assert rows(response) == [
        [
            title,
            company,
            "Собеседование",
            "150000",
            "2026-12-01",
            "2026-12-05 00:30",
            "2026-12-08",
            "https://example.org/jobs/42",
        ]
    ]
    assert "Личная заметка" not in response.content.decode("utf-8-sig")


@pytest.mark.parametrize("stage", JobApplication.Status)
def test_status_labels_and_empty_cells(signed, owner, stage):
    owner.applications.create(title="Вакансия", company="Линия", status=stage)
    assert rows(signed.get(reverse("applications:export"))) == [
        ["Вакансия", "Линия", stage.label, "", "", "", "", ""]
    ]


def test_zero_salary_and_owner_scope_despite_query_params(signed, owner, other_record):
    first = owner.applications.create(title="Первая", company="Сфера", salary=0)
    second = owner.applications.create(
        title="Вторая", company="Линия", status=JobApplication.Status.OFFER
    )
    response = signed.get(
        reverse("applications:export"),
        {
            "q": "Нет совпадения",
            "status": "rejected",
            "sort": "oldest",
            "user_id": other_record.user_id,
        },
    )
    assert rows(response) == [
        [second.title, second.company, "Получен оффер", "", "", "", "", ""],
        [first.title, first.company, "Сохранена", "0", "", "", "", ""],
    ]


def test_empty_owner_exports_only_headers(signed, other_record):
    assert (
        rows(signed.get(reverse("applications:export"), {"user": other_record.user_id}))
        == []
    )


def test_superuser_scope(client, django_user_model, other_record):
    admin = django_user_model.objects.create_superuser(username="export_admin")
    admin.applications.create(title="Своя запись", company="Орбита")
    client.force_login(admin)
    response = client.get(
        reverse("applications:export"), {"user_id": other_record.user_id}
    )
    assert rows(response) == [
        ["Своя запись", "Орбита", "Сохранена", "", "", "", "", ""]
    ]


def test_order_by_created_then_id(signed, owner):
    newest, lower, higher = [
        owner.applications.create(title=title, company="Бюро")
        for title in ("Новая", "Ранняя", "Поздняя")
    ]
    owner.applications.filter(pk__in=[lower.pk, higher.pk]).update(
        created_at=datetime(2025, 1, 1, tzinfo=UTC)
    )
    assert [row[0] for row in rows(signed.get(reverse("applications:export")))] == [
        newest.title,
        higher.title,
        lower.title,
    ]


@pytest.mark.parametrize(
    ("value", "quoted"),
    [
        ("=1+1", True),
        ("+1", True),
        ("-1", True),
        ("@имя", True),
        ("  =1+1", True),
        ("\u00a0+1", True),
        ("\tкоманда", True),
        ("\rстрока", True),
        ("\nстрока", True),
        (" \t строка", True),
        ("  \r\n", True),
        ("  Компания", False),
        ("C++ разработчик", False),
        ("21-12", False),
        ('Текст; "@имя"\nПродолжение', False),
        ("'=1+1", False),
    ],
)
def test_text_cell_safety_and_source_unchanged(signed, owner, value, quoted):
    record = owner.applications.create(
        title=value, company=value, vacancy_url=value, salary=0
    )
    before = list(JobApplication.objects.values())
    response = signed.get(reverse("applications:export"))
    expected = ("'" if quoted else "") + value
    assert rows(response) == [
        [expected, expected, "Сохранена", "0", "", "", "", expected]
    ]
    assert list(JobApplication.objects.values()) == before
    record.refresh_from_db()
    assert record.title == record.company == record.vacancy_url == value


@pytest.mark.parametrize("size", [0, 25])
def test_single_application_query(signed, owner, size):
    JobApplication.objects.bulk_create(
        [
            JobApplication(user=owner, title=f"Инженер {n}", company="Маяк")
            for n in range(size)
        ]
    )
    with CaptureQueriesContext(connection) as captured:
        response = signed.get(reverse("applications:export"))
    assert len(rows(response)) == size
    business = [
        q["sql"].upper()
        for q in captured
        if JobApplication._meta.db_table.upper() in q["sql"].upper()
    ]
    assert len(business) == 1
    assert (
        "SELECT" in business[0]
        and "JOIN" not in business[0]
        and '"NOTES"' not in business[0]
    )


@pytest.mark.parametrize("route", ["dashboard", "applications:list"])
def test_export_link_is_unfiltered_with_visible_scope(signed, route):
    html = signed.get(reverse(route), {"q": "python"}).content.decode()
    assert f'href="{reverse("applications:export")}"' in html
    assert "Экспорт CSV" in html and "все ваши отклики" in html

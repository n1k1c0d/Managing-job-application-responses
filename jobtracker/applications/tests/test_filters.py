from datetime import datetime, timezone
from urllib.parse import parse_qs, urlsplit

import pytest
from django.urls import reverse
from django.utils.html import escape

from applications.models import JobApplication


@pytest.fixture
def catalog(owner, django_user_model):
    status = JobApplication.Status
    rows = [
        ("Python Engineer", "Orbit", status.SAVED, 120000, 3),
        ("Data Analyst", "Python Lab", status.INTERVIEW, 0, 4),
        ("Python Lead", "Mayak", status.INTERVIEW, 180000, 2),
        ("Operations", "Delta", status.OFFER, None, 3),
        ("QA Engineer", "Orbit", status.APPLIED, 120000, 1),
        ("Designer", "Bureau", status.REJECTED, None, 5),
    ]
    for title, company, stage, salary, day in rows:
        record = owner.applications.create(
            title=title, company=company, status=stage, salary=salary
        )
        owner.applications.filter(pk=record.pk).update(
            created_at=datetime(2026, 1, day, tzinfo=timezone.utc)
        )

    other = django_user_model.objects.create_user(username="other_filter_owner")
    return other.applications.create(
        title="Private Python", company="Orbit", status=status.INTERVIEW, salary=250000
    )


@pytest.fixture
def get_list(client, owner, catalog):
    client.force_login(owner)

    def fetch(**params):
        response = client.get(reverse("applications:list"), params)
        assert response.status_code == 200
        records = list(response.context["applications"])
        assert all(record.user_id == owner.pk for record in records)
        assert catalog.title not in response.content.decode()
        assert f"Найдено откликов: {len(records)}" in response.content.decode()
        return response, [record.title for record in records]

    return fetch


NEWEST = [
    "Designer",
    "Data Analyst",
    "Operations",
    "Python Engineer",
    "Python Lead",
    "QA Engineer",
]


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({}, NEWEST),
        ({"q": ""}, NEWEST),
        ({"q": "   "}, NEWEST),
        ({"q": "ENGINEER"}, ["Python Engineer", "QA Engineer"]),
        ({"q": "rBi"}, ["Python Engineer", "QA Engineer"]),
        ({"q": "  Python   lab  "}, ["Data Analyst"]),
        ({"q": "yth"}, ["Data Analyst", "Python Engineer", "Python Lead"]),
        ({"q": "Private"}, []),
        ({"q": "No such job"}, []),
        ({"q": "%"}, []),
        ({"q": "_"}, []),
        ({"status": "saved"}, ["Python Engineer"]),
        ({"status": "interview"}, ["Data Analyst", "Python Lead"]),
        ({"status": "applied"}, ["QA Engineer"]),
        ({"status": "offer"}, ["Operations"]),
        ({"status": "rejected"}, ["Designer"]),
        ({"status": "unknown"}, NEWEST),
        ({"status": "", "sort": ""}, NEWEST),
        ({"sort": "newest"}, NEWEST),
        ({"sort": "salary"}, NEWEST),
        (
            {"sort": "oldest"},
            [
                "QA Engineer",
                "Python Lead",
                "Python Engineer",
                "Operations",
                "Data Analyst",
                "Designer",
            ],
        ),
        (
            {"sort": "salary_desc"},
            [
                "Python Lead",
                "QA Engineer",
                "Python Engineer",
                "Data Analyst",
                "Designer",
                "Operations",
            ],
        ),
        (
            {"sort": "salary_asc"},
            [
                "Data Analyst",
                "Python Engineer",
                "QA Engineer",
                "Python Lead",
                "Operations",
                "Designer",
            ],
        ),
        ({"q": "python", "status": "interview"}, ["Data Analyst", "Python Lead"]),
        (
            {"q": "python", "status": "interview", "sort": "salary_desc"},
            ["Python Lead", "Data Analyst"],
        ),
        (
            {"q": "python", "status": "interview", "sort": "-company"},
            ["Data Analyst", "Python Lead"],
        ),
        (
            {"q": "python", "status": "bad", "sort": "oldest"},
            ["Python Lead", "Python Engineer", "Data Analyst"],
        ),
    ],
)
def test_result_membership_and_order(get_list, params, expected):
    _, titles = get_list(**params)
    assert titles == expected


def test_filter_controls_and_reset(get_list):
    response, titles = get_list(q="  Python  ", status="interview", sort="salary_desc")
    html = response.content.decode()
    assert titles == ["Python Lead", "Data Analyst"]
    assert 'name="q" value="Python"' in html
    assert '<option value="interview" selected>' in html
    assert '<option value="salary_desc" selected>' in html
    assert f'<a href="{reverse("applications:list")}">Сбросить</a>' in html
    reset, titles = get_list()
    assert titles == NEWEST
    assert (reset.context["q"], reset.context["status"], reset.context["sort"]) == (
        "",
        "",
        "newest",
    )


def test_literal_markup_is_escaped(get_list, owner):
    query = "<em>R&D</em>"
    owner.applications.create(title=query, company="Studio")
    response, titles = get_list(q=query)
    assert titles == [query]
    html = response.content.decode()
    assert str(escape(query)) in html and query not in html


def test_search_at_length_limit(get_list, owner):
    title = "я" * 200
    owner.applications.create(title=title, company="Studio")
    response, titles = get_list(q=title.upper())
    assert titles == [title]
    assert not response.context["search_error"]


@pytest.mark.parametrize(
    ("query", "message"),
    [("я" * 201, "не более 200 символов"), ("qa\x00", "недопустимый символ")],
)
def test_invalid_search_preserves_other_controls(get_list, query, message):
    response, titles = get_list(q=query, status="interview", sort="salary_desc")
    assert titles == ["Python Lead", "Data Analyst"]
    assert message in response.content.decode()


def test_empty_states_are_owner_scoped(get_list, owner):
    no_matches = "По заданным параметрам ничего не найдено"
    no_records = "У вас пока нет откликов"
    filtered, titles = get_list(status="interview", q="Private")
    assert titles == []
    assert no_matches in filtered.content.decode()
    assert no_records not in filtered.content.decode()
    owner.applications.all().delete()
    empty, titles = get_list(status="interview", q="Private")
    assert titles == []
    assert no_records in empty.content.decode()
    assert no_matches not in empty.content.decode()


def test_list_request_is_read_only(get_list):
    records = JobApplication.objects.order_by("pk").values()
    before = list(records)
    get_list(q="orbit", sort="salary_asc", status="saved")
    assert list(records.all()) == before


def test_guest_redirect_keeps_query(client):
    url = reverse("applications:list")
    response = client.get(url, {"q": "python", "status": "interview"})
    assert response.status_code == 302
    target = urlsplit(response.url)
    assert target.path == reverse("accounts:login")
    assert parse_qs(target.query)["next"] == [f"{url}?q=python&status=interview"]

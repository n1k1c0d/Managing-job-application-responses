from datetime import UTC, date, datetime, timedelta
from unittest.mock import patch

import pytest
from django.urls import reverse
from django.utils import timezone

from applications.models import JobApplication

Status = JobApplication.Status
# Moscow is already on January 2. The exclusive local midnight seven days later
# is January 8 at 21:00 UTC, earlier than NOW + seven 24-hour intervals.
NOW = datetime(2026, 1, 1, 21, 30, tzinfo=UTC)
TODAY = date(2026, 1, 2)
END = datetime(2026, 1, 8, 21, tzinfo=UTC)
DAY = timedelta(days=1)


@pytest.fixture
def clock():
    with patch("applications.views.timezone", wraps=timezone) as clock:
        clock.now.return_value = NOW
        yield clock


@pytest.fixture
def visit(client, owner, clock):
    client.force_login(owner)

    def get(**params):
        calls = clock.now.call_count
        response = client.get(reverse("dashboard"), params)
        assert response.status_code == 200
        assert clock.now.call_count == calls + 1
        return response

    return get


def check_events(response, overdue=(), today=(), interviews=()):
    for group, counter, expected in (
        ("overdue_follow_ups", "overdue_count", overdue),
        ("today_follow_ups", "today_count", today),
        ("upcoming_interviews", "upcoming_interviews_count", interviews),
    ):
        assert list(response.context[group]) == list(expected)
        assert response.context[counter] == len(expected)


@pytest.mark.parametrize("stage", [Status.APPLIED, Status.INTERVIEW])
@pytest.mark.parametrize("offset", [-1, 0, 1, None])
def test_contact_date(visit, owner, stage, offset):
    record = owner.applications.create(
        title="Python Developer",
        company="Орбита",
        status=stage,
        follow_up_at=TODAY + offset * DAY if offset is not None else None,
    )
    check_events(
        visit(),
        overdue=[record] if offset == -1 else [],
        today=[record] if offset == 0 else [],
    )


@pytest.mark.parametrize("stage", [Status.SAVED, Status.OFFER, Status.REJECTED])
@pytest.mark.parametrize("due", [TODAY - DAY, TODAY])
def test_inactive_contact_statuses(visit, owner, stage, due):
    owner.applications.create(
        title="Архив",
        company="Атлас",
        status=stage,
        follow_up_at=due,
        interview_at=NOW + DAY,
    )
    check_events(visit())


@pytest.mark.parametrize(
    ("when", "included"),
    [
        (NOW - timedelta(microseconds=1), False),
        (NOW, True),
        (NOW + timedelta(hours=4), True),
        (NOW + DAY, True),
        (END - timedelta(microseconds=1), True),
        (END, False),
        (END + DAY, False),
        (None, False),
    ],
)
def test_interview_window(visit, owner, when, included):
    record = owner.applications.create(
        title="Backend Developer",
        company="Сфера",
        status=Status.INTERVIEW,
        interview_at=when,
    )
    check_events(visit(), interviews=[record] if included else [])


def test_applied_with_interview_time_is_not_an_interview(visit, owner):
    owner.applications.create(
        title="Инженер", company="Орбита", status=Status.APPLIED, interview_at=NOW + DAY
    )
    check_events(visit())


def test_rollover_at_local_midnight(visit, owner, clock):
    record = owner.applications.create(
        title="Контакт",
        company="Орбита",
        status=Status.INTERVIEW,
        follow_up_at=TODAY - DAY,
        interview_at=END - timedelta(hours=1),
    )
    clock.now.return_value = NOW.replace(hour=20, minute=59, second=59)
    check_events(visit(), today=[record])
    clock.now.return_value = NOW.replace(hour=21, minute=0)
    check_events(visit(), overdue=[record], interviews=[record])


def test_simultaneous_events_order_links_and_local_time(visit, owner):
    def make(title, due, when):
        return owner.applications.create(
            title=title,
            company="Линия",
            status=Status.INTERVIEW,
            follow_up_at=due,
            interview_at=when,
        )

    late = make("Позже", TODAY, NOW + 2 * DAY)
    first = make("Раньше", TODAY, NOW + DAY)
    tied = make("То же время", TODAY, NOW + DAY)
    yesterday = make("Вчера", TODAY - DAY, None)
    tied_yesterday = make("Тоже вчера", TODAY - DAY, None)
    oldest = make("Позавчера", TODAY - 2 * DAY, None)
    response = visit()
    check_events(
        response,
        [oldest, yesterday, tied_yesterday],
        [late, first, tied],
        [first, tied, late],
    )
    html = response.content.decode()
    assert "03.01.2026 00:30" in html and "02.01.2026" in html
    assert "Требуют внимания" in html and "На данный момент нет событий" not in html
    assert (
        first.get_absolute_url() in html
        and reverse("applications:update", args=[first.pk]) in html
    )
    assert response.context["stats"]["total"] == 6


def test_private_empty_state(visit, django_user_model):
    other = django_user_model.objects.create_user(username="another_reminder_owner")
    for due in [TODAY - DAY, TODAY]:
        other.applications.create(
            title="Чужой отклик",
            company="Чужая компания",
            status=Status.INTERVIEW,
            follow_up_at=due,
            interview_at=NOW,
        )
    response = visit(user_id=other.pk)
    check_events(response)
    assert response.context["stats"]["total"] == 0
    html = response.content.decode()
    assert (
        "На данный момент нет событий, требующих внимания" in html
        and "Чужой отклик" not in html
    )


def test_manage_dates_through_crud(visit, owner, client):
    payload = {
        "title": "Инженер",
        "company": "Атлас",
        "status": Status.INTERVIEW,
        "follow_up_at": "2026-01-01",
        "interview_at": "2026-01-03T11:00",
    }
    assert client.post(reverse("applications:create"), payload).status_code == 302
    record = owner.applications.get()
    check_events(visit(), overdue=[record], interviews=[record])
    assert record.interview_at == datetime(2026, 1, 3, 8, tzinfo=UTC)
    edit = reverse("applications:update", args=[record.pk])

    def change(**fields):
        payload.update(fields)
        assert client.post(edit, payload).status_code == 302
        record.refresh_from_db()
        return visit()

    check_events(change(follow_up_at="2026-01-03", interview_at="2026-01-10T09:00"))
    assert record.follow_up_at == TODAY + DAY
    check_events(
        change(follow_up_at="2026-01-02", interview_at="2026-01-04T10:00"),
        today=[record],
        interviews=[record],
    )
    check_events(change(follow_up_at="", interview_at=""))
    assert record.follow_up_at is None and record.interview_at is None
    check_events(
        change(
            follow_up_at="2026-01-02",
            interview_at="2026-01-03T10:00",
            status=Status.REJECTED,
        )
    )
    assert record.status == Status.REJECTED and record.follow_up_at == TODAY
    check_events(change(status=Status.INTERVIEW), today=[record], interviews=[record])
    assert (
        client.post(reverse("applications:delete", args=[record.pk])).status_code == 302
    )
    assert not owner.applications.exists()
    check_events(visit())


def test_get_does_not_change_records(visit, owner):
    owner.applications.create(
        title="Инженер",
        company="Атлас",
        status=Status.INTERVIEW,
        follow_up_at=TODAY - DAY,
        interview_at=NOW - DAY,
    )
    rows = owner.applications.order_by("pk").values()
    before = list(rows)
    check_events(visit(), overdue=[owner.applications.get()])
    assert list(rows.all()) == before


def test_guest_redirects_before_reminder_queries(client, db, django_assert_num_queries):
    with django_assert_num_queries(0):
        response = client.get(reverse("dashboard"))
    assert response.status_code == 302
    assert response.url == f"{reverse('accounts:login')}?next=/"

import pytest
from django.http import JsonResponse
from django.urls import include, path, reverse, reverse_lazy
from django.views.generic import DeleteView, DetailView, ListView, UpdateView

from applications.mixins import OwnerRequiredMixin
from applications.models import JobApplication

pytestmark = pytest.mark.urls(__name__)


class OwnedList(OwnerRequiredMixin, ListView):
    queryset = JobApplication.objects.order_by("pk")

    def render_to_response(self, context, **kwargs):
        return JsonResponse(
            {"ids": list(context["object_list"].values_list("pk", flat=True))}
        )


class OwnedDetail(OwnerRequiredMixin, DetailView):
    model = JobApplication

    def render_to_response(self, context, **kwargs):
        return JsonResponse({"id": context["object"].pk})


class OwnedUpdate(OwnerRequiredMixin, UpdateView):
    model = JobApplication
    fields = ["title"]
    success_url = reverse_lazy("owned-list")


class OwnedDelete(OwnerRequiredMixin, DeleteView):
    model = JobApplication
    success_url = reverse_lazy("owned-list")


# Only pytest selects this URLconf. The project URLconf supplies login and admin.
urlpatterns = [
    path("test-applications/", OwnedList.as_view(), name="owned-list"),
    path("test-applications/<int:pk>/", OwnedDetail.as_view(), name="owned-detail"),
    path(
        "test-applications/<int:pk>/edit/", OwnedUpdate.as_view(), name="owned-update"
    ),
    path(
        "test-applications/<int:pk>/delete/", OwnedDelete.as_view(), name="owned-delete"
    ),
    path("", include("config.urls")),
]


@pytest.fixture
def other_owner(db, django_user_model):
    return django_user_model.objects.create_user(username="demo_second_owner")


@pytest.fixture
def records(application, owner, other_owner):
    second = owner.applications.create(title="Аналитик", company="Орбита")
    third = other_owner.applications.create(title="Инженер", company="Маяк")
    return application, second, third


def test_first_owner_sees_only_own_records(client, owner, other_owner, records):
    first, second, _ = records
    client.force_login(owner)
    response = client.get(reverse("owned-list"), {"user_id": other_owner.pk})

    assert response.status_code == 200
    assert response.json()["ids"] == [first.pk, second.pk]


def test_second_owner_sees_only_own_record(client, other_owner, records):
    _, _, third = records
    client.force_login(other_owner)
    response = client.get(reverse("owned-list"))

    assert response.status_code == 200
    assert response.json()["ids"] == [third.pk]


def test_user_without_records_gets_empty_list(client, django_user_model, records):
    client.force_login(django_user_model.objects.create_user(username="demo_empty"))
    response = client.get(reverse("owned-list"))

    assert response.status_code == 200
    assert response.json()["ids"] == []


def test_owner_can_read_own_record(client, owner, records):
    first, _, _ = records
    client.force_login(owner)
    response = client.get(reverse("owned-detail", args=[first.pk]))

    assert response.status_code == 200
    assert response.json()["id"] == first.pk


def test_foreign_and_missing_records_both_return_404(client, owner, records):
    _, _, third = records
    client.force_login(owner)
    for pk in (third.pk, third.pk + 1):
        response = client.get(reverse("owned-detail", args=[pk]))
        assert response.status_code == 404
        assert third.title not in response.content.decode()


@pytest.mark.parametrize(
    ("route", "method"),
    [
        ("owned-list", "get"),
        ("owned-detail", "get"),
        ("owned-update", "post"),
        ("owned-delete", "post"),
    ],
)
def test_guest_is_redirected_before_object_access(client, route, method):
    url = reverse(route, args=[] if route == "owned-list" else [1])
    response = getattr(client, method)(url)

    assert response.status_code == 302
    assert response.url == f"{reverse('accounts:login')}?next={url}"


@pytest.mark.parametrize("route", ["owned-update", "owned-delete"])
def test_foreign_write_returns_404_and_preserves_record(client, owner, records, route):
    _, _, third = records
    client.force_login(owner)
    record = JobApplication.objects.filter(pk=third.pk)
    before = record.values().get()

    response = client.post(reverse(route, args=[third.pk]), {"title": "Изменено"})

    assert response.status_code == 404
    assert record.values().get() == before


def test_regular_owner_cannot_open_admin(client, owner):
    client.force_login(owner)
    url = reverse("admin:applications_jobapplication_changelist")

    response = client.get(url)

    assert response.status_code == 302
    assert response.url == f"{reverse('admin:login')}?next={url}"


def test_superuser_can_see_all_owners_in_admin(admin_client, records):
    response = admin_client.get(reverse("admin:applications_jobapplication_changelist"))

    assert response.status_code == 200
    assert set(response.context["cl"].result_list) == set(records)


def test_user_deletion_removes_only_their_records(owner, records):
    _, _, third = records
    owner.delete()

    assert list(JobApplication.objects.all()) == [third]


def test_superuser_has_only_own_records_in_personal_views(
    admin_client, admin_user, records
):
    own = admin_user.applications.create(title="Тестировщик", company="Вектор")
    response = admin_client.get(reverse("owned-list"))

    assert response.status_code == 200
    assert response.json()["ids"] == [own.pk]
    assert (
        admin_client.get(reverse("owned-detail", args=[records[0].pk])).status_code
        == 404
    )

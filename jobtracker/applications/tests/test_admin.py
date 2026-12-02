from django.urls import reverse

from applications.models import JobApplication


def test_home_leads_to_admin_login(client):
    response = client.get(reverse("home"), follow=True)

    assert response.redirect_chain == [
        (reverse("admin:index"), 302),
        (f"{reverse('admin:login')}?next={reverse('admin:index')}", 302),
    ]
    assert response.status_code == 200
    assert "username" in response.context["form"].fields


def test_admin_manages_application(admin_client, admin_user):
    list_url = reverse("admin:applications_jobapplication_changelist")
    add_url = reverse("admin:applications_jobapplication_add")
    add_form = admin_client.get(add_url).context["adminform"].form
    assert {"created_at", "updated_at"}.isdisjoint(add_form.fields)
    form = {
        "user": admin_user.pk,
        "company": "Орбита",
        "title": "Разработчик",
        "vacancy_url": "example.org/jobs/1",
        "status": JobApplication.Status.SAVED,
    }

    created = admin_client.post(add_url, form)
    assert created.status_code == 302
    assert created.url == list_url
    application = admin_user.applications.get(title="Разработчик")
    assert application.vacancy_url == "https://example.org/jobs/1"

    for term in (form["company"], form["title"], admin_user.username):
        result = admin_client.get(list_url, {"q": term})
        assert list(result.context["cl"].result_list) == [application]
    assert not admin_client.get(list_url, {"q": "Маяк"}).context["cl"].result_count

    change_url = reverse(
        "admin:applications_jobapplication_change", args=[application.pk]
    )
    form.update(status=JobApplication.Status.INTERVIEW, salary=150000)
    assert admin_client.post(change_url, form).status_code == 302
    application.refresh_from_db()
    assert application.status == JobApplication.Status.INTERVIEW
    assert application.salary == 150000
    for status, expected in [("interview", [application]), ("saved", [])]:
        filtered = admin_client.get(list_url, {"status__exact": status})
        assert list(filtered.context["cl"].result_list) == expected

    delete_url = reverse(
        "admin:applications_jobapplication_delete", args=[application.pk]
    )
    assert admin_client.post(delete_url, {"post": "yes"}).status_code == 302
    assert not JobApplication.objects.filter(pk=application.pk).exists()


def test_staff_without_model_permissions_cannot_access(db, client, django_user_model):
    staff = django_user_model.objects.create_user(username="demo_staff", is_staff=True)
    client.force_login(staff)
    for action in ("changelist", "add"):
        url = reverse(f"admin:applications_jobapplication_{action}")
        assert client.get(url).status_code == 403

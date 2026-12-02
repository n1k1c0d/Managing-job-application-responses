from django.urls import reverse

from applications.models import JobApplication


def test_home_leads_to_admin_login(client):
    response = client.get(reverse("home"), follow=True)

    assert response.redirect_chain == [
        (reverse("admin:index"), 302),
        (f"{reverse('admin:login')}?next={reverse('admin:index')}", 302),
    ]
    assert response.status_code == 200


def test_superuser_can_log_in_and_view_applications(client, admin_user, application):
    password = "only-used-in-the-test-database"
    admin_user.set_password(password)
    admin_user.save(update_fields=["password"])
    list_url = reverse("admin:applications_jobapplication_changelist")

    response = client.post(
        reverse("admin:login"),
        {"username": admin_user.username, "password": password, "next": list_url},
        follow=True,
    )

    assert response.redirect_chain == [(list_url, 302)]
    assert response.status_code == 200
    assert application.title in response.content.decode()


def test_regular_user_cannot_view_applications(client, owner):
    client.force_login(owner)
    list_url = reverse("admin:applications_jobapplication_changelist")

    response = client.get(list_url)

    assert response.status_code == 302
    assert response.url == f"{reverse('admin:login')}?next={list_url}"


def test_staff_without_model_permissions_cannot_access(db, client, django_user_model):
    staff = django_user_model.objects.create_user(username="demo_staff", is_staff=True)
    client.force_login(staff)
    for action in ("changelist", "add"):
        url = reverse(f"admin:applications_jobapplication_{action}")
        assert client.get(url).status_code == 403


def test_admin_creates_application(admin_client, owner):
    add_url = reverse("admin:applications_jobapplication_add")
    add_form = admin_client.get(add_url).context["adminform"].form
    assert {"created_at", "updated_at"}.isdisjoint(add_form.fields)

    response = admin_client.post(
        add_url,
        {
            "user": owner.pk,
            "company": "Орбита",
            "title": "Разработчик",
            "vacancy_url": "example.org/jobs/1",
            "status": JobApplication.Status.SAVED,
        },
    )

    assert response.status_code == 302
    assert response.url == reverse("admin:applications_jobapplication_changelist")
    created = owner.applications.get(title="Разработчик", company="Орбита")
    assert created.vacancy_url == "https://example.org/jobs/1"


def test_admin_edits_application(admin_client, application):
    change_url = reverse(
        "admin:applications_jobapplication_change", args=[application.pk]
    )
    response = admin_client.post(
        change_url,
        {
            "user": application.user_id,
            "company": application.company,
            "title": application.title,
            "status": JobApplication.Status.INTERVIEW,
            "salary": 150000,
        },
    )

    assert response.status_code == 302
    application.refresh_from_db()
    assert application.status == JobApplication.Status.INTERVIEW
    assert application.salary == 150000


def test_admin_search_and_status_filter(admin_client, application):
    list_url = reverse("admin:applications_jobapplication_changelist")
    link = reverse("admin:applications_jobapplication_change", args=[application.pk])
    for term in (application.company, application.title, application.user.username):
        response = admin_client.get(list_url, {"q": term})
        assert link in response.content.decode()
    for query in ({"q": "Маяк"}, {"status__exact": "interview"}):
        assert link not in admin_client.get(list_url, query).content.decode()
    assert (
        link in admin_client.get(list_url, {"status__exact": "saved"}).content.decode()
    )


def test_admin_deletes_application(admin_client, application):
    delete_url = reverse(
        "admin:applications_jobapplication_delete", args=[application.pk]
    )
    assert admin_client.post(delete_url, {"post": "yes"}).status_code == 302
    assert not JobApplication.objects.filter(pk=application.pk).exists()

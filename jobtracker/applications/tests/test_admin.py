from django.urls import reverse

from applications.models import Application


def test_home_leads_to_admin_login(client):
    response = client.get(reverse("home"), follow=True)

    assert response.redirect_chain == [
        (reverse("admin:index"), 302),
        (f"{reverse('admin:login')}?next={reverse('admin:index')}", 302),
    ]
    assert response.status_code == 200
    assert "username" in response.context["form"].fields


def test_admin_manages_application(admin_client):
    list_url = reverse("admin:applications_application_changelist")
    form = {
        "company": "Орбита",
        "position": "Разработчик",
        "vacancy_url": "example.org/jobs/1",
        "status": Application.Status.APPLIED,
        "applied_on": "2026-12-01",
    }

    created = admin_client.post(reverse("admin:applications_application_add"), form)
    assert created.status_code == 302
    assert created.url == list_url
    application = Application.objects.get(company="Орбита", position="Разработчик")
    assert application.vacancy_url == "https://example.org/jobs/1"

    result = admin_client.get(list_url, {"q": "Орбита", "status__exact": "applied"})
    assert list(result.context["cl"].result_list) == [application]
    other_status = admin_client.get(list_url, {"status__exact": "rejected"})
    assert not other_status.context["cl"].result_list.exists()

    change_url = reverse("admin:applications_application_change", args=[application.pk])
    form["status"] = Application.Status.INTERVIEW
    updated = admin_client.post(change_url, form)
    assert updated.status_code == 302
    application.refresh_from_db()
    assert application.status == Application.Status.INTERVIEW

    delete_url = reverse("admin:applications_application_delete", args=[application.pk])
    deleted = admin_client.post(delete_url, {"post": "yes"})
    assert deleted.status_code == 302
    assert not Application.objects.filter(pk=application.pk).exists()

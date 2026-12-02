import pytest


@pytest.fixture
def owner(db, django_user_model):
    return django_user_model.objects.create_user(username="demo_owner")


@pytest.fixture
def application(owner):
    return owner.applications.create(title="Разработчик", company="Орбита")

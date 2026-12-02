import runpy
from pathlib import Path

import pytest
from django.core.exceptions import ImproperlyConfigured


def read_settings():
    return runpy.run_path(str(Path(__file__).with_name("settings.py")))


@pytest.mark.parametrize(("raw", "expected"), [(" Yes ", True), ("OFF", False)])
def test_environment_types(monkeypatch, raw, expected):
    monkeypatch.setenv("DJANGO_DEBUG", raw)
    monkeypatch.setenv("DJANGO_ALLOWED_HOSTS", "localhost, 127.0.0.1, ")
    monkeypatch.setenv("POSTGRES_PORT", "5433")

    settings = read_settings()

    assert settings["DEBUG"] is expected
    assert settings["ALLOWED_HOSTS"] == ["localhost", "127.0.0.1"]
    assert settings["DATABASES"]["default"]["PORT"] == 5433


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("DJANGO_SECRET_KEY", None),
        ("POSTGRES_PASSWORD", "  "),
        ("DJANGO_DEBUG", "maybe"),
        ("POSTGRES_PORT", "invalid"),
        ("POSTGRES_PORT", "0"),
        ("POSTGRES_PORT", "65536"),
    ],
)
def test_invalid_environment_names_the_parameter(monkeypatch, name, value):
    monkeypatch.setenv("PYTHON_DOTENV_DISABLED", "1")
    if value is None:
        monkeypatch.delenv(name, raising=False)
    else:
        monkeypatch.setenv(name, value)

    with pytest.raises(ImproperlyConfigured, match=name):
        read_settings()

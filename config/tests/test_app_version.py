"""Tests for APP_VERSION loading, context processor, footer, and .gitignore."""

from pathlib import Path

import pytest
from django.test import RequestFactory, override_settings
from django.urls import reverse

REPO_ROOT = Path(__file__).resolve().parent.parent.parent


# Settings loader tests


def test_load_app_version_with_version_file(tmp_path):
    from config.settings import load_app_version

    version_file = tmp_path / "VERSION"
    version_file.write_text("v1.2.3\n", encoding="utf-8")
    assert load_app_version(base_dir=tmp_path) == "v1.2.3"


def test_load_app_version_no_file(tmp_path):
    from config.settings import load_app_version

    assert load_app_version(base_dir=tmp_path) == ""


def test_load_app_version_empty_file(tmp_path):
    from config.settings import load_app_version

    (tmp_path / "VERSION").write_text("", encoding="utf-8")
    assert load_app_version(base_dir=tmp_path) == ""


def test_load_app_version_whitespace_only(tmp_path):
    from config.settings import load_app_version

    (tmp_path / "VERSION").write_text("   \n\t\n  ", encoding="utf-8")
    assert load_app_version(base_dir=tmp_path) == ""


def test_load_app_version_env_wins_over_file(tmp_path):
    from config.settings import load_app_version

    (tmp_path / "VERSION").write_text("v1.0.0\n", encoding="utf-8")
    assert load_app_version(base_dir=tmp_path, environ={"DJANGO_APP_VERSION": "v2.0.0"}) == "v2.0.0"


def test_load_app_version_env_blank_falls_back_to_file(tmp_path):
    from config.settings import load_app_version

    (tmp_path / "VERSION").write_text("v1.0.0\n", encoding="utf-8")
    assert load_app_version(base_dir=tmp_path, environ={"DJANGO_APP_VERSION": ""}) == "v1.0.0"
    assert load_app_version(base_dir=tmp_path, environ={"DJANGO_APP_VERSION": "   "}) == "v1.0.0"


def test_load_app_version_first_line_only(tmp_path):
    from config.settings import load_app_version

    (tmp_path / "VERSION").write_text("v1.2.3\nv4.5.6\n", encoding="utf-8")
    assert load_app_version(base_dir=tmp_path) == "v1.2.3"


def test_load_app_version_directory_not_file(tmp_path):
    from config.settings import load_app_version

    (tmp_path / "VERSION").mkdir()
    assert load_app_version(base_dir=tmp_path) == ""


def test_load_app_version_undecodable_bytes(tmp_path):
    from config.settings import load_app_version

    (tmp_path / "VERSION").write_bytes(b"\xff\xfe")
    assert load_app_version(base_dir=tmp_path) == ""


# Context processor tests


def test_context_processor_returns_app_version(settings):
    from accounts.context_processors import app_name

    request = RequestFactory().get("/")
    with override_settings(APP_VERSION="v9.9.9"):
        ctx = app_name(request)
    assert ctx["APP_VERSION"] == "v9.9.9"


def test_context_processor_empty_when_not_set(settings):
    from accounts.context_processors import app_name

    request = RequestFactory().get("/")
    with override_settings(APP_VERSION=""):
        ctx = app_name(request)
    assert ctx["APP_VERSION"] == ""


# Footer tests


@pytest.mark.django_db
def test_footer_shows_version_for_anonymous_user(client, settings):
    settings.APP_VERSION = "v9.9.9"
    resp = client.get(reverse("about"))
    assert resp.status_code == 200
    html = resp.content.decode()
    assert "wm-site-footer-version" in html
    assert "v9.9.9" in html
    # Version should be inside the footer
    assert "<footer" in html
    footer_start = html.index("<footer")
    version_pos = html.index("v9.9.9")
    assert version_pos > footer_start


@pytest.mark.django_db
def test_footer_shows_version_for_signed_in_user(client, settings, player, login):
    settings.APP_VERSION = "v9.9.9"
    resp = login(player).get(reverse("about"))
    assert resp.status_code == 200
    html = resp.content.decode()
    assert "wm-site-footer-version" in html
    assert "v9.9.9" in html
    # Version should appear after "Suggest a feature"
    suggest_pos = html.index("Suggest a feature")
    version_pos = html.index("v9.9.9")
    assert version_pos > suggest_pos


@pytest.mark.django_db
def test_footer_shows_whats_new_link_when_no_version(client, settings):
    settings.APP_VERSION = ""
    resp = client.get(reverse("about"))
    assert resp.status_code == 200
    html = resp.content.decode()
    assert "wm-site-footer-version" in html
    assert "What's new" in html


# .gitignore tests


def test_gitignore_has_version():
    gitignore = REPO_ROOT / ".gitignore"
    content = gitignore.read_text()
    # Should have /VERSION (root only) or VERSION
    lines = [
        line.strip() for line in content.splitlines() if line.strip() and not line.startswith("#")
    ]
    assert "/VERSION" in lines or "VERSION" in lines

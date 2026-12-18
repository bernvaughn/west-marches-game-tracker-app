import re
from datetime import UTC, datetime
from pathlib import Path

import pytest
from django.contrib.staticfiles import finders
from django.urls import reverse

from accounts.design_tokens import read_tokens
from core.area_themes import area_theme_failures
from play_sessions.models import PlaySession

ROOT = ".wm-theme-sessions"
CSS = "css/sessions.css"


def _strip(name, drop_theme_blocks):
    text = Path(finders.find(name)).read_text(encoding="utf-8")
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    if drop_theme_blocks:
        text = re.sub(r"[^{}]*\.wm-theme-sessions\s*\{[^}]*\}", "", text)
    return text


@pytest.mark.story("U618")
@pytest.mark.story("U622")
def test_theme_pairs_pass_in_light_and_dark():
    failures = area_theme_failures(
        "sessions", CSS, ROOT, site_light=read_tokens(), site_dark=read_tokens("dark")
    )
    assert failures == []


@pytest.mark.story("U618")
@pytest.mark.story("U621")
@pytest.mark.django_db
@pytest.mark.parametrize("name", ["calendar", "detail", "agenda"])
def test_pages_carry_theme_root(login, club_admin, club, name):
    client = login(club_admin)
    if name == "calendar":
        url = reverse("play_sessions:calendar", args=[club.slug])
    elif name == "agenda":
        url = reverse("downtime:agenda", args=[club.slug])
    else:
        session = PlaySession.objects.create(
            club=club, title="Table", starts_at=datetime(2030, 3, 5, 19, 0, tzinfo=UTC)
        )
        url = reverse("play_sessions:session_detail", args=[club.slug, session.pk])
    resp = client.get(url)
    html = resp.content.decode()
    assert resp.status_code == 200
    assert "wm-themed wm-theme-sessions" in html
    assert 'class="wm-themed-decor wm-campaign-candle" aria-hidden="true"' in html


@pytest.mark.story("U618")
def test_colours_live_in_properties():
    for name, drop in ((CSS, True), ("css/agenda.css", False)):
        text = _strip(name, drop)
        assert not re.findall(r"#[0-9a-fA-F]{3,8}\b|rgba?\(\s*\d", text), name


@pytest.mark.story("U618")
def test_tilt_stops_for_reduced_motion_and_text_is_not_faded():
    text = _strip(CSS, False)
    assert re.search(r"prefers-reduced-motion: reduce\)\s*\{[^@]*rotate: none", text)
    for sel, body in re.findall(r"([^{}]*\.wm-campaign-table[^{}]*)\{([^}]*)\}", text):
        for m in re.finditer(r"opacity:\s*([\d.]+)", body):
            assert m.group(1) in ("1", ".35") and "candle" in sel or m.group(1) == "1", sel

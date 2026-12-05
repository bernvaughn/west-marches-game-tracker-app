"""Tests for the wheel result visibility fix on phone."""

from pathlib import Path

import pytest
from bs4 import BeautifulSoup
from django.conf import settings
from django.template.loader import render_to_string
from django.urls import reverse

from downtime import services

pytestmark = [pytest.mark.django_db, pytest.mark.story("D3")]


def test_result_body_has_data_wheel_result_and_aria_live(character, action, entries):
    """The result body template includes data-wheel-result and aria-live."""
    services.award(character, 3)
    result = services.spend(character, action, None)

    html = render_to_string(
        "downtime/play/_result_body.html",
        {"result": result, "entry": result.entry, "items": [], "balance": 2},
    )
    soup = BeautifulSoup(html, "html.parser")
    result_div = soup.select_one("[data-wheel-result]")
    assert result_div is not None
    assert result_div.get("aria-live") == "polite"
    assert result_div.get("tabindex") == "-1"
    assert result_div.has_attr("class") and "wm-wheel-result" in result_div["class"]


def test_result_body_shows_prize_text(character, action, entries):
    """The result body shows the prize text (coins and label)."""
    services.award(character, 3)
    result = services.spend(character, action, None)

    html = render_to_string(
        "downtime/play/_result_body.html",
        {"result": result, "entry": result.entry, "items": [], "balance": 2},
    )
    assert "Bread" in html
    assert "1 sp" in html  # coins rendered via coins filter
    assert "sp" in html or "gp" in html or "cp" in html


def test_downtime_wheel_js_has_scrollIntoView():
    """downtime_wheel.js contains scrollIntoView call for revealing the result."""
    js = (Path(settings.BASE_DIR) / "static/js/downtime_wheel.js").read_text()
    assert "scrollIntoView" in js
    assert 'block: "nearest"' in js or "block: 'nearest'" in js
    assert "revealResult" in js


def test_downtime_css_has_phone_media_block():
    """downtime.css has the phone @media block for the legend."""
    css = (Path(settings.BASE_DIR) / "static/css/areas/downtime.css").read_text()
    assert "@media (max-width: 575.98px)" in css
    assert ".wm-wheel { max-width: 240px; }" in css
    assert ".wm-wheel-legend" in css
    assert "grid-template-columns: repeat(2, 1fr)" in css
    assert ".wm-wheel-legend .text-muted { display: none; }" in css
    assert ".wm-wheel-result { scroll-margin-bottom: 4rem; }" in css


def test_replay_modal_renders_with_wheel_and_result(
    login, club, player, character, action, entries
):
    """The replay modal renders both the wheel and the result body."""
    services.award(character, 3)
    result = services.spend(character, action, None)

    # The replay endpoint includes spin=True, so the wheel is rendered
    url = reverse("downtime:replay", args=[club.slug, result.pk])
    r = login(player).get(url, HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    body = r.content.decode()
    assert "data-downtime-wheel" in body
    assert "data-wheel-result" in body
    assert result.entry.label in body

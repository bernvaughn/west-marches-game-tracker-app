import datetime
from types import SimpleNamespace

import pytest
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone

from player_items.models import PlayerItem

pytestmark = pytest.mark.django_db


def _group(items):
    day = datetime.date(2026, 12, 18)
    return SimpleNamespace(
        total_quantity=1, holder_count=1, open_count=1, first_date=day, last_date=day, items=items
    )


@pytest.mark.story("U640")
def test_review_page_uses_house_date(club, club_admin, character, login):
    PlayerItem.objects.create(club=club, character=character, name="Sword", quantity=1)
    page = login(club_admin).get(reverse("player_items:review", args=[club.slug])).content.decode()
    today = timezone.localdate()
    assert f"{today.day} {today.strftime('%b %Y')}" in page
    assert today.isoformat() not in page


@pytest.mark.story("U660")
def test_empty_review_page_shows_empty_panel(club, club_admin, login):
    page = login(club_admin).get(reverse("player_items:review", args=[club.slug])).content.decode()
    assert "wm-empty" in page
    assert "Nothing to review" in page
    assert "No open player-item groups" not in page


@pytest.mark.story("U640")
@pytest.mark.story("U641")
def test_inbox_preview_house_date_and_pill(character):
    item = SimpleNamespace(
        character=character,
        name="Sword",
        quantity=1,
        review="open",
        get_review_display=lambda: "Open",
        created=datetime.datetime(2026, 12, 18, 9, 0),
    )
    html = render_to_string("player_items/_inbox_preview.html", {"group": _group([item])})
    assert "18 Dec 2026" in html
    assert "2026-12-18" not in html
    assert "wm-badge--warning" in html


@pytest.mark.story("U660")
def test_inbox_preview_empty_group_shows_panel():
    html = render_to_string("player_items/_inbox_preview.html", {"group": _group([])})
    assert "wm-empty" in html
    assert "<table" not in html

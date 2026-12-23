import pytest
from django.template.loader import render_to_string
from django.urls import reverse

from agent_access.mcp.tools_characters import get_character

pytestmark = pytest.mark.story("U989")


def test_no_character_page_says_history(login, player, club):
    body = login(player).get(reverse("ledger:index", args=[club.slug])).content.decode()
    assert "<title>History" in body.replace("\n", "").replace("  ", "")
    assert "Club ledger" not in body


def test_archive_body_says_history():
    body = render_to_string("player_characters/characters/_archive_body.html", {"mode": "archive"})
    assert "history" in body
    assert "ledger" not in body.lower()


def test_dashboard_awards_link_says_see_all_history(login, player, club, character):
    from ledger.services import Line, record

    record(character, "award", [Line(coins=100)], note="x")
    body = login(player).get(reverse("club_home", args=[club.slug]), follow=True).content.decode()
    assert ">See all history<" in body


def test_get_character_docstring_has_no_ledger_word():
    fn = getattr(get_character, "fn", get_character)
    assert "ledger" not in (fn.__doc__ or "").lower()

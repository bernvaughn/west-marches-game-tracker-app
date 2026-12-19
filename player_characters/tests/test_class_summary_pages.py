"""Dashboard, selector and print pack show every class."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from accounts.models import Membership
from character_options.models import CharacterClass
from player_characters.models import Character, CharacterAddedClass

pytestmark = pytest.mark.story("U358")


@pytest.fixture
def wizard(club):
    return CharacterClass.objects.create(club=club, name="Wizard")


@pytest.fixture
def single(character, char_class):
    character.class_option = char_class
    character.char_class = "Fighter"
    character.level = 3
    character.save()
    return character


def make_multi(character, wizard):
    CharacterAddedClass.objects.create(character=character, character_class=wizard, levels=2)
    character.level = 5
    character.save()
    return character


@pytest.fixture
def multi(single, wizard):
    return make_multi(single, wizard)


def get(login, player, name, *args):
    return login(player).get(reverse(name, args=args))


def count_queries(login, player, name, *args):
    client = login(player)
    client.get(reverse(name, args=args))  # warm one-time site settings row
    with CaptureQueriesContext(connection) as ctx:
        resp = client.get(reverse(name, args=args))
    assert resp.status_code == 200
    return len(ctx), resp


def class_queries(login, player, name, *args):
    """Count queries that read class rows; other page code has its own per-character cost."""
    client = login(player)
    client.get(reverse(name, args=args))
    with CaptureQueriesContext(connection) as ctx:
        client.get(reverse(name, args=args))
    return sum(
        "characteraddedclass" in q["sql"] or "character_options_characterclass" in q["sql"]
        for q in ctx.captured_queries
    )


def test_dashboard_single(login, player, club, single):
    html = get(login, player, "accounts:player_dashboard", club.slug).content.decode()
    assert "Fighter" in html
    assert "Fighter 3" not in html


def test_dashboard_multi(login, player, club, multi):
    html = get(login, player, "accounts:player_dashboard", club.slug).content.decode()
    assert "Fighter 3 / Wizard 2" in html


def test_dashboard_query_count_matches(login, player, club, single, wizard):
    url = ("accounts:player_dashboard", club.slug)
    single_count, _ = count_queries(login, player, *url)
    make_multi(single, wizard)
    multi_count, _ = count_queries(login, player, *url)
    assert multi_count == single_count


def test_no_character_page_lists_every_class(login, player, club, multi, monkeypatch):
    monkeypatch.setattr("accounts.views.dashboard.selected_character", lambda request: None)
    html = get(login, player, "accounts:player_dashboard", club.slug).content.decode()
    assert "Fighter 3 / Wizard 2" in html


def test_no_character_page_query_count_is_flat(login, player, club, multi, wizard, monkeypatch):
    monkeypatch.setattr("accounts.views.dashboard.selected_character", lambda request: None)
    url = ("accounts:player_dashboard", club.slug)
    one = class_queries(login, player, *url)
    owner = Membership.objects.get(user=player, club=club)
    for name in ("Bo", "Cy"):
        extra = Character.objects.create(
            club=club, owner=owner, name=name, char_class="Fighter", level=3
        )
        make_multi(extra, wizard)
    three = class_queries(login, player, *url)
    assert three == one


def test_dashboard_preview_json(login, player, club, single, wizard):
    url = ("accounts:character_preview", club.slug, single.pk)
    single_count, resp = count_queries(login, player, *url)
    assert resp.json()["char_class"] == "Fighter"
    make_multi(single, wizard)
    multi_count, resp = count_queries(login, player, *url)
    assert resp.json()["char_class"] == "Fighter 3 / Wizard 2"
    assert multi_count == single_count


def test_selector_preview_json(login, player, club, single, wizard):
    url = ("characters:preview", club.slug, single.pk)
    single_count, resp = count_queries(login, player, *url)
    assert resp.json()["class"] == "Fighter"
    make_multi(single, wizard)
    multi_count, resp = count_queries(login, player, *url)
    assert resp.json()["class"] == "Fighter 3 / Wizard 2"
    assert multi_count == single_count


def test_print_pack(login, player, club, single, wizard):
    url = ("characters:print_session_pack", club.slug, single.pk)
    single_count, resp = count_queries(login, player, *url)
    assert "Fighter, Level 3." in resp.content.decode()
    make_multi(single, wizard)
    multi_count, resp = count_queries(login, player, *url)
    assert "Fighter 3 / Wizard 2" in resp.content.decode()
    assert multi_count == single_count

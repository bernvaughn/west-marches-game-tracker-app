from datetime import timedelta

import pytest
from django.template.loader import render_to_string
from django.test import RequestFactory
from django.urls import reverse
from django.utils import timezone

from accounts import hints
from accounts.models import HintDismissal, Membership
from player_characters.models import Character

pytestmark = pytest.mark.django_db


def url():
    return reverse("accounts:dismiss_hint", args=["club-a"])


@pytest.fixture
def pm(club, player):
    return Membership.objects.get(user=player, club=club)


@pytest.mark.story("U1250")
def test_dismiss_creates_row_and_refreshes(pm, club):
    first = hints.dismiss(pm, "todo:rumours")
    assert first.club == club
    old = HintDismissal.objects.get(pk=first.pk)
    HintDismissal.objects.filter(pk=old.pk).update(dismissed_at=timezone.now() - timedelta(days=3))
    hints.dismiss(pm, "todo:rumours")
    assert HintDismissal.objects.count() == 1
    assert hints.dismissed_at(pm, "todo:rumours") > timezone.now() - timedelta(minutes=1)


@pytest.mark.story("U1250")
def test_bad_key_raises(pm):
    with pytest.raises(ValueError):
        hints.dismiss(pm, "Bad Key")


@pytest.mark.story("U1251")
def test_member_and_character_rows_are_separate(pm, character):
    hints.dismiss(pm, "a")
    assert hints.dismissed_at(pm, "a", character) is None
    hints.dismiss(pm, "a", character)
    assert HintDismissal.objects.count() == 2
    hints.clear(pm, "a", character)
    assert hints.dismissed_at(pm, "a") is not None
    assert hints.dismissed_at(pm, "a", character) is None
    hints.clear(pm, "a", character)


@pytest.mark.story("U1254")
def test_dismissed_keys_one_query(pm, character, django_assert_num_queries):
    hints.dismiss(pm, "a")
    hints.dismiss(pm, "b", character)
    hints.dismiss(pm, "c")
    with django_assert_num_queries(1):
        found = hints.dismissed_keys(pm, ["a", "b"], [character])
    assert set(found) == {("a", None), ("b", character.pk)}
    with django_assert_num_queries(0):
        assert hints.dismissed_keys(pm, []) == {}


@pytest.mark.story("U1250")
def test_view_own_member_level(club, player, login, pm):
    resp = login(player).post(url(), {"key": "todo:rumours"})
    assert resp.status_code == 302
    assert resp["Location"] == reverse("accounts:player_dashboard", args=["club-a"])
    assert hints.dismissed_at(pm, "todo:rumours") is not None


@pytest.mark.story("U1251")
def test_view_own_character(club, player, character, login, pm):
    resp = login(player).post(url(), {"key": "a", "character": character.pk})
    assert resp.status_code == 302
    assert hints.dismissed_at(pm, "a", character) is not None
    assert hints.dismissed_at(pm, "a") is None


@pytest.mark.story("U1252")
def test_other_members_character_refused(club, other_player, character, login):
    resp = login(other_player).post(url(), {"key": "a", "character": character.pk})
    assert resp.status_code == 404
    assert HintDismissal.objects.count() == 0


@pytest.mark.story("U1252")
def test_other_club_character_refused(club, other_club, player, login):
    stranger = Membership.objects.create(
        user=type(player).objects.create_user("x@example.com", password="pw", display_name="X"),
        club=other_club,
    )
    foreign = Character.objects.create(club=other_club, owner=stranger, name="Zed")
    resp = login(player).post(url(), {"key": "a", "character": foreign.pk})
    assert resp.status_code == 404
    assert login(player).post(url(), {"key": "a", "character": "x"}).status_code == 404


@pytest.mark.story("U1252")
def test_refusals(club, player, site_admin, login):
    assert login(player).get(url()).status_code == 405
    assert login(player).post(url(), {"key": "Bad Key"}).status_code == 400
    assert login(site_admin).post(url(), {"key": "a"}).status_code == 403


@pytest.mark.story("U1253")
def test_htmx_empty_ok(club, player, login):
    resp = login(player).post(url(), {"key": "a"}, headers={"HX-Request": "true"})
    assert resp.status_code == 200
    assert resp.content == b""


@pytest.mark.story("U1253")
def test_next_redirect(club, player, login):
    client = login(player)
    resp = client.post(url(), {"key": "a", "next": "/c/club-a/accounts/"})
    assert resp["Location"] == "/c/club-a/accounts/"
    resp = client.post(url(), {"key": "a", "next": "https://evil.example/"})
    assert resp["Location"] == reverse("accounts:player_dashboard", args=["club-a"])


@pytest.mark.story("U1253")
def test_include_renders(club, character):
    request = RequestFactory().get("/c/club-a/dashboard/")
    html = render_to_string(
        "components/dismiss_hint.html",
        {"key": "todo:rumours", "character": character, "club": club, "request": request},
        request=request,
    )
    assert 'action="/c/club-a/accounts/hints/dismiss/"' in html
    assert 'hx-post="/c/club-a/accounts/hints/dismiss/"' in html
    assert 'name="key" value="todo:rumours"' in html
    assert f'name="character" value="{character.pk}"' in html
    assert ">Dismiss<" in html
    custom = render_to_string(
        "components/dismiss_hint.html",
        {"key": "a", "club": club, "label": "Hide"},
        request=request,
    )
    assert ">Hide<" in custom
    assert 'name="character"' not in custom

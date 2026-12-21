"""Tests for the play copy list, rename, delete and the dashboard link."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from play_tracker.models import PlayCopy
from play_tracker.tests import factories
from play_tracker.tracker import tracker_for
from tests.html_utils import strip_tokens

pytestmark = [pytest.mark.django_db, pytest.mark.story("U768")]


@pytest.fixture
def owner_m(club, player):
    return Membership.objects.get(user=player, club=club)


@pytest.fixture
def wiz(club, owner_m):
    return factories.wizard(club, owner_m)


def _url(name, club, pk):
    return reverse(f"play_tracker:{name}", args=[club.slug, pk])


def test_sheet_lists_copies_and_opens_newest(club, wiz, login, player):
    first = factories.make_play_copy(wiz, name="Old one")
    newest = factories.make_play_copy(wiz, name="Fresh one")
    response = login(player).get(reverse("characters:detail", args=[club.slug, wiz.pk]))
    html = response.content.decode()
    assert "Play copies" in html and "Old one" in html and "Fresh one" in html
    assert "Open Fresh one" in html
    assert _url("play_copy", club, newest.pk) in html
    assert _url("list", club, wiz.pk) in html
    assert first.pk != newest.pk


def test_sheet_has_no_list_without_copies(club, wiz, login, player):
    response = login(player).get(reverse("characters:detail", args=[club.slug, wiz.pk]))
    assert b"Play copies" not in response.content


def test_list_newest_first_and_hides_deleted(club, wiz, login, player):
    a = factories.make_play_copy(wiz, name="Alpha")
    b = factories.make_play_copy(wiz, name="Bravo")
    gone = factories.make_play_copy(wiz, name="Gone")
    gone.soft_delete()
    response = login(player).get(_url("list", club, wiz.pk))
    assert response.status_code == 200
    assert list(response.context["copies"]) == [b, a]
    assert "Gone" not in strip_tokens(response)


def test_list_access(club, wiz, login, player, game_master, club_admin, other_player):
    factories.make_play_copy(wiz)
    for user in (player, game_master, club_admin):
        assert login(user).get(_url("list", club, wiz.pk)).status_code == 200
    assert login(other_player).get(_url("list", club, wiz.pk)).status_code == 404


def test_list_empty(club, wiz, login, player):
    response = login(player).get(_url("list", club, wiz.pk))
    assert b"No play copies yet." in response.content


def test_rename(club, wiz, login, player):
    copy = factories.make_play_copy(wiz)
    before = PlayCopy.objects.get(pk=copy.pk).updated_at
    response = login(player).post(_url("rename", club, copy.pk), {"name": "  Boss fight "})
    assert response.status_code == 302
    copy.refresh_from_db()
    assert copy.name == "Boss fight"
    assert copy.updated_at == before


def test_rename_blank_returns_default(club, wiz, login, player):
    copy = factories.make_play_copy(wiz, name="Custom")
    login(player).post(_url("rename", club, copy.pk), {"name": ""})
    copy.refresh_from_db()
    assert copy.name == "" and copy.display_name.startswith("Play copy, ")


def test_rename_too_long_refused(club, wiz, login, player):
    copy = factories.make_play_copy(wiz, name="Keep")
    login(player).post(_url("rename", club, copy.pk), {"name": "x" * 81})
    copy.refresh_from_db()
    assert copy.name == "Keep"


def test_rename_other_player_and_deleted_404(club, wiz, login, player, other_player):
    copy = factories.make_play_copy(wiz)
    assert login(other_player).post(_url("rename", club, copy.pk), {"name": "x"}).status_code == 404
    copy.soft_delete()
    assert login(player).post(_url("rename", club, copy.pk), {"name": "x"}).status_code == 404


def test_delete_confirm_page_and_fragment(club, wiz, login, player):
    copy = factories.make_play_copy(wiz, name="Doomed")
    client = login(player)
    page = client.get(_url("delete", club, copy.pk))
    assert page.status_code == 200 and b"<html" in page.content
    assert b"Doomed" in page.content
    fragment = client.get(_url("delete", club, copy.pk), HTTP_HX_REQUEST="true")
    assert fragment.status_code == 200 and b"<html" not in fragment.content
    assert b"Delete Doomed?" in fragment.content
    copy.refresh_from_db()
    assert copy.deleted_at is None


def test_delete_post_is_soft_and_gone_everywhere(club, wiz, login, player):
    copy = factories.make_play_copy(wiz)
    PlayCopy.objects.filter(pk=copy.pk).update(notes="secret", conditions=["prone"])
    client = login(player)
    response = client.post(_url("delete", club, copy.pk))
    assert response.status_code == 302
    copy.refresh_from_db()
    assert copy.deleted_at is not None and copy.notes == "" and copy.conditions == []
    assert client.get(_url("play_copy", club, copy.pk)).status_code == 404
    assert client.post(_url("rename", club, copy.pk), {"name": "x"}).status_code == 404
    assert client.get(_url("delete", club, copy.pk)).status_code == 404
    assert client.post(_url("delete", club, copy.pk)).status_code == 404


def test_cannot_act_character_copy_is_read_only(club, wiz, login, player):
    copy = factories.make_play_copy(wiz)
    wiz.archived_at = timezone.now()
    wiz.save()
    client = login(player)
    assert client.post(_url("delete", club, copy.pk)).status_code == 404
    assert client.post(_url("rename", club, copy.pk), {"name": "x"}).status_code == 404
    assert client.get(_url("list", club, wiz.pk)).status_code == 200


def test_dashboard_card(club, wiz, login, player):
    client = login(player)
    dash = reverse("accounts:player_dashboard", args=[club.slug])
    without = client.get(dash)
    assert b"dashboard-card-play-copy" not in without.content
    with CaptureQueriesContext(connection) as base:
        client.get(dash)
    factories.make_play_copy(wiz, name="Older")
    newest = factories.make_play_copy(wiz, name="Newest")
    with CaptureQueriesContext(connection) as with_copy:
        response = client.get(dash)
    html = response.content.decode()
    assert "dashboard-card-play-copy" in html
    assert _url("play_copy", club, newest.pk) in html
    assert len(with_copy) <= len(base) + 1


def test_old_copy_keeps_locked_in_numbers(club, wiz, login, player):
    copy = factories.make_play_copy(wiz)
    old_line = copy.snapshot["header"]["class_line"]
    wiz.level = 7
    wiz.save()
    assert any(b.key == "slot-4" for b in tracker_for(wiz).boxes)
    assert all(b["key"] != "slot-4" for b in copy.snapshot["boxes"])
    client = login(player)
    for url in (_url("list", club, wiz.pk), _url("play_copy", club, copy.pk)):
        html = client.get(url).content.decode()
        assert "Level 5" in html or old_line in html
        assert "slot-4" not in html

"""The First steps card on the club home (U1046)."""

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, Membership
from accounts.tests.test_club_settings_one_save import _post_data, _url

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1046")]


def _home(club):
    return reverse("club_home", args=[club.slug])


def test_admin_sees_card_with_five_links(club, club_admin, login):
    body = login(club_admin).get(_home(club)).content.decode()
    assert 'id="first-steps"' in body
    assert "0 of 5 done" in body
    for name in ("club_settings", "whitelist"):
        assert reverse(f"accounts:{name}", args=[club.slug]) in body
    assert reverse("shops:index", args=[club.slug]) in body
    assert body.count("To do") >= 5


def test_gm_and_player_see_no_card(club, game_master, player, login):
    assert b"first-steps" not in login(game_master).get(_home(club)).content
    resp = login(player).get(_home(club))
    assert b"first-steps" not in resp.content


def test_dismissed_hides_card(club, club_admin, login):
    Membership.objects.filter(user=club_admin).update(first_steps_dismissed_at=timezone.now())
    assert b'id="first-steps"' not in login(club_admin).get(_home(club)).content


@pytest.mark.story("U1411")
def test_all_done_shows_dismiss_card(club, club_admin, login, monkeypatch):
    import accounts.templatetags.first_steps_tags as tags

    monkeypatch.setattr(tags, "all_done", lambda rows: True)
    body = login(club_admin).get(_home(club)).content.decode()
    assert 'id="first-steps"' in body
    assert "All first steps are done." in body
    assert ">Dismiss<" in body
    assert "To do" not in body
    assert "Hide this card" not in body


@pytest.mark.story("U1411")
def test_open_steps_keep_hide_button(club, club_admin, login):
    body = login(club_admin).get(_home(club)).content.decode()
    assert "Hide this card" in body
    assert "All first steps are done." not in body


def test_done_step_and_dismiss_form(club, club_admin, login):
    Club.objects.filter(pk=club.pk).update(settings_saved_at=timezone.now())
    client = login(club_admin)
    body = client.get(_home(club)).content.decode()
    assert "1 of 5 done" in body
    action = reverse("accounts:dismiss_home_notice", args=[club.slug, "first_steps"])
    assert f'action="{action}"' in body
    assert f'name="next" value="{_home(club)}"' in body
    client.post(action, {"next": _home(club)})
    assert b'id="first-steps"' not in client.get(_home(club)).content


def test_settings_save_sets_timestamp_once(club, club_admin, login):
    client = login(club_admin)
    assert client.post(_url(club), _post_data(club)).status_code == 302
    first = Club.objects.get(pk=club.pk).settings_saved_at
    assert first is not None
    client.post(_url(club), _post_data(club))
    assert Club.objects.get(pk=club.pk).settings_saved_at == first


def test_invalid_settings_post_leaves_it_unset(club, club_admin, login):
    resp = login(club_admin).post(_url(club), _post_data(club, timezone="Nowhere/Land"))
    assert resp.status_code == 200
    assert Club.objects.get(pk=club.pk).settings_saved_at is None

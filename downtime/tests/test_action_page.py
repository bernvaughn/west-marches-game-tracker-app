import re
from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from downtime import services
from downtime.models import DowntimeAction, DowntimeEntry, DowntimeResult

pytestmark = [pytest.mark.django_db, pytest.mark.story("U2467")]


def _make(club, name="Job", **kw):
    action = DowntimeAction.objects.create(club=club, name=name, **kw)
    DowntimeEntry.objects.create(action=action, label="Bread", weight=1, coins=10)
    return action


def _url(club, action):
    return reverse("downtime:action", args=[club.slug, action.pk])


def _start_button(body):
    return re.search(r'<button[^>]*type="submit"[^>]*>\s*Start<', body)


def test_live_action_shows_card_and_links(club, player, character, login):
    action = _make(club, "Bakery")
    services.award(character, 3)
    body = login(player).get(_url(club, action)).content.decode()
    assert "Bakery" in body and "Possible rewards" in body
    assert "Back to Town" in body and "All downtime actions" in body
    assert _start_button(body)
    assert "3</strong> downtime point" in body


def test_list_links_names_to_page(club, player, character, login):
    action = _make(club, "Bakery")
    body = login(player).get(reverse("downtime:play", args=[club.slug])).content.decode()
    assert f'href="{_url(club, action)}"' in body


def test_no_character(club, player, login):
    action = _make(club)
    body = login(player).get(_url(club, action)).content.decode()
    assert "You have no character." in body
    assert not _start_button(body)


def test_not_enough_points(club, player, character, login):
    action = _make(club, cost=3)
    body = login(player).get(_url(club, action)).content.decode()
    assert "Not enough downtime points." in body


def test_upcoming_shows_date_and_no_start(club, player, character, login):
    services.award(character, 5)
    start = timezone.localdate() + timedelta(days=5)
    action = _make(club, "Later Job", start_date=start)
    client = login(player)
    for url in (
        _url(club, action),
        reverse("downtime:play", args=[club.slug]) + "?availability=upcoming",
    ):
        body = client.get(url).content.decode()
        assert "Starts on" in body
        assert not _start_button(body)


def test_ended_and_held_are_404_for_player(club, player, character, login):
    ended = _make(club, "Old", end_date=timezone.localdate() - timedelta(days=1))
    held = _make(club, "Held", held_by_goal=True)
    client = login(player)
    assert client.get(_url(club, ended)).status_code == 404
    assert client.get(_url(club, held)).status_code == 404


def test_other_club_is_404(club, other_club, player, login):
    action = _make(other_club)
    url = reverse("downtime:action", args=[club.slug, action.pk])
    assert login(player).get(url).status_code == 404


def test_gm_sees_ended_with_note_and_no_start(club, game_master, login):
    ended = _make(club, "Old", end_date=timezone.localdate() - timedelta(days=1))
    held = _make(club, "Held", held_by_goal=True)
    client = login(game_master)
    body = client.get(_url(club, ended)).content.decode()
    assert "Ended" in body and not _start_button(body)
    body = client.get(_url(club, held)).content.decode()
    assert "Waits for a club goal" in body and not _start_button(body)


def test_start_from_page(club, player, character, login):
    action = _make(club)
    services.award(character, 2)
    client = login(player)
    page = client.get(_url(club, action)).content.decode()
    assert f'name="next" value="{_url(club, action)}"' in page
    response = client.post(
        reverse("downtime:spend", args=[club.slug, action.pk]), {"next": _url(club, action)}
    )
    assert response.status_code == 302
    assert DowntimeResult.objects.filter(character=character, action=action).exists()
    assert services.balance(character) == 1


def test_spend_error_returns_to_page(club, player, character, login):
    action = _make(club, cost=3)
    response = login(player).post(
        reverse("downtime:spend", args=[club.slug, action.pk]), {"next": _url(club, action)}
    )
    assert response.status_code == 302 and response.url == _url(club, action)


def test_htmx_refresh_returns_card_and_points(club, player, character, login):
    action = _make(club)
    services.award(character, 2)
    body = login(player).get(_url(club, action), HTTP_HX_REQUEST="true").content.decode()
    assert 'id="downtime-jobs"' in body and 'hx-swap-oob="true"' in body
    assert "<html" not in body


def test_dashboard_saving_card_links_to_page(club, player, character, login):
    action = _make(club, cost=3)
    Membership.objects.get(user=player, club=club)
    from downtime import saving

    saving.set_goal(character, action)
    body = (
        login(player).get(reverse("accounts:player_dashboard", args=[club.slug])).content.decode()
    )
    assert f'href="{_url(club, action)}"' in body

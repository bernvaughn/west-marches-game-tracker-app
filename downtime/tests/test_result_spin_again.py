"""U1017: the result pop-up offers a paid "Spin again" only when the character can pay."""

import pytest
from django.urls import reverse

from downtime import services
from downtime.models import DowntimePointEntry, DowntimeResult
from ledger.models import LedgerEntry

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1017")]


def url(name, club, *args):
    return reverse(f"downtime:{name}", args=[club.slug, *args])


def _result(character, action, user):
    services.award(character, action.cost)
    return services.spend(character, action, user)


def _popup(client, club, result):
    return client.get(url("result", club, result.pk), HTTP_HX_REQUEST="true").content.decode()


def test_no_spin_again_without_points(login, club, player, character, action, entries):
    result = _result(character, action, player)
    assert services.balance(character) == 0
    html = _popup(login(player), club, result)
    assert "wm-spin-again" not in html
    assert "Earn 1 downtime point" in html
    assert "Watch again" in html


def test_spin_again_shows_cost_and_spend_url(login, club, player, character, action, entries):
    result = _result(character, action, player)
    services.award(character, action.cost)
    html = _popup(login(player), club, result)
    assert f"Spin again ({action.cost} point)" in html
    assert url("spend", club, action.pk) in html


def test_other_viewer_gets_no_paid_button(
    login, club, player, game_master, character, action, entries
):
    result = _result(character, action, player)
    services.award(character, action.cost)
    html = _popup(login(game_master), club, result)
    assert "wm-spin-again" not in html


def test_spend_with_too_few_points_changes_nothing(login, club, player, character, action, entries):
    client = login(player)
    before = (
        services.balance(character),
        DowntimeResult.objects.count(),
        DowntimePointEntry.objects.count(),
        LedgerEntry.objects.count(),
    )
    r = client.post(url("spend", club, action.pk), follow=True)
    assert "enough downtime points" in r.content.decode()
    r = client.post(url("spend", club, action.pk), HTTP_HX_REQUEST="true")
    assert r.status_code in (200, 204, 302)
    assert "wm-spin-again" not in r.content.decode()
    r = client.get(url("play", club))
    assert "enough downtime points" in r.content.decode()
    after = (
        services.balance(character),
        DowntimeResult.objects.count(),
        DowntimePointEntry.objects.count(),
        LedgerEntry.objects.count(),
    )
    assert after == before

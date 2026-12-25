"""The to-do card replaces the Quick actions, Quests and Downtime cards (U552)."""

from datetime import timedelta
from pathlib import Path

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.dashboard_providers import get_provider
from accounts.features import set_feature
from downtime import services as downtime_services
from downtime.models import DowntimeAction, DowntimeEntry
from player_characters.junk import JunkMark

pytestmark = [pytest.mark.django_db, pytest.mark.story("U552")]


def _dashboard(login, player, club):
    resp = login(player).get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 200
    return resp.content.decode()


def _junk(character, item, give):
    give(character, item, 1)
    JunkMark.objects.create(character=character, item=item, quantity=1)


def test_old_cards_are_gone(club, player, character, login):
    html = _dashboard(login, player, club)
    for key in ("quick_actions", "quests", "downtime"):
        assert f"dashboard-card-{key}" not in html
        assert get_provider(key) is None


def test_junk_row_opens_sell_modal(club, player, character, item, give, login):
    _junk(character, item, give)
    html = _dashboard(login, player, club)
    url = reverse("accounts:quick_action_sell_junk", args=[club.slug])
    assert f'hx-get="{url}"' in html
    assert 'hx-target="#app-modal .modal-content"' in html
    assert "data-app-modal" in html


def test_one_quest_row_opens_turnin_modal(club, player, character, quest, item, give, login):
    give(character, item, 2)
    html = _dashboard(login, player, club)
    url = reverse("accounts:dashboard_quest_turnin", args=[club.slug, quest.pk])
    assert f'hx-get="{url}"' in html
    assert quest.name in html


def test_two_quests_row_links_to_board(club, player, character, quest, item, give, login):
    from quests.models import Quest, QuestRequirement

    second = Quest.objects.create(club=club, name="Second quest")
    QuestRequirement.objects.create(quest=second, item=item, quantity=1)
    give(character, item, 2)
    html = _dashboard(login, player, club)
    board = reverse("quests:index", args=[club.slug])
    assert f'href="{board}"' in html
    assert "Turn in 2 quests" in html
    assert "dashboard_quest_turnin" not in html
    assert "partial/quest_turnin/" not in html


def test_downtime_row_links_to_board(club, player, character, login):
    action = DowntimeAction.objects.create(
        club=club, name="Bakery", cost=1, start_date=timezone.localdate() - timedelta(days=1)
    )
    DowntimeEntry.objects.create(action=action, label="Bread", weight=1, coins=10, order=0)
    downtime_services.award(character, 1, note="t", by=player)
    html = _dashboard(login, player, club)
    assert f'href="{reverse("downtime:play", args=[club.slug])}"' in html


def test_buy_potions_link_follows_shops_feature(club, player, character, login, monkeypatch):
    monkeypatch.setattr("accounts.dashboard_ready.has_healing_potions", lambda *a: True)
    url = reverse("accounts:quick_action_buy_potions", args=[club.slug])
    assert f'hx-get="{url}"' in _dashboard(login, player, club)
    set_feature(club, "shops", False)
    club.refresh_from_db()
    assert url not in _dashboard(login, player, club)


def test_ready_partial_is_200_for_a_character(club, player, character, login):
    # The hidden-when-empty root is covered in test_dashboard_ready.py.
    resp = login(player).get(reverse("accounts:dashboard_partial", args=[club.slug, "ready"]))
    assert resp.status_code == 200
    assert 'id="dashboard-card-ready"' in resp.content.decode()


def test_refresh_events_map_to_ready():
    js = (Path(__file__).resolve().parents[2] / "static/js/dashboard.js").read_text()
    for event in ("questCompleted", "junkChanged"):
        assert f'{event}: ["ready"]' in js
    assert 'downtimeSpent: ["ready", "saving"]' in js

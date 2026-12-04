"""Tests for the Ready-for-the-next-session dashboard card (story U173)."""

from datetime import timedelta
from types import SimpleNamespace

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from accounts.dashboard_providers import (
    QuestsDashboardProvider,
    get_provider,
)
from accounts.models import Club, Membership, User
from downtime import services as downtime_services
from downtime.models import DowntimeAction, DowntimeEntry
from ledger.services import Line, record
from play_sessions.models import PlayerRSVP, PlaySession
from player_characters.junk import get_junk_summary, set_junk
from player_characters.models import Character
from quests.models import Quest, QuestCompletion, QuestRequirement, QuestReward
from starting_equipment.models import StartingEquipmentTemplate


def _membership(player, club):
    return Membership.objects.get(user=player, club=club)


def _provider_request(club, player):
    request = SimpleNamespace()
    request.club = club
    request.user = player
    return request


def _upcoming_session(club, title="The Whispering Caves", days=2, cancelled=False):
    now = timezone.now()
    return PlaySession.objects.create(
        club=club,
        title=title,
        starts_at=now + timedelta(days=days),
        ends_at=now + timedelta(days=days, hours=4),
        cancelled=cancelled,
    )


def _ended_session(club, title="The Sunless Cellar", days=2):
    now = timezone.now()
    return PlaySession.objects.create(
        club=club,
        title=title,
        starts_at=now - timedelta(days=days),
        ends_at=now - timedelta(days=days) + timedelta(hours=4),
        cancelled=False,
    )


def _dashboard_get(login, player, club):
    c = login(player)
    return c.get(reverse("accounts:player_dashboard", args=[club.slug]))


def _ready_result(club, player, character):
    provider = get_provider("ready")
    return provider.get_context(
        _provider_request(club, player), club, character, _membership(player, club)
    )


# ---------------------------------------------------------------------------
# Fixtures for downtime
# ---------------------------------------------------------------------------


@pytest.fixture
def downtime_action(club):
    return DowntimeAction.objects.create(
        club=club,
        name="Work at a bakery",
        cost=1,
        start_date=timezone.localdate() - timedelta(days=1),
    )


@pytest.fixture
def downtime_entries(downtime_action):
    return [
        DowntimeEntry.objects.create(
            action=downtime_action, label="Bread", weight=3, coins=10, order=0
        ),
        DowntimeEntry.objects.create(action=downtime_action, label="Nothing", weight=1, order=1),
    ]


# ---------------------------------------------------------------------------
# Provider attributes and grid position
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_provider_attributes(club, player, character, login):
    provider = get_provider("ready")
    quick_actions = get_provider("quick_actions")

    assert provider.key == "ready"
    assert provider.order < quick_actions.order
    assert provider.template == "accounts/_dashboard_ready.html"

    # An upcoming session makes the card show even with no rows.
    _upcoming_session(club)
    content = _dashboard_get(login, player, club).content.decode()
    assert 'id="dashboard-card-ready"' in content
    assert 'id="dashboard-card-quests"' in content
    assert content.index('id="dashboard-card-ready"') < content.index('id="dashboard-card-quests"')


# ---------------------------------------------------------------------------
# Hide rule
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_hidden_when_no_session_and_no_rows(club, player, character, login):
    # Default character: no XP, no class/background, no junk, no ready quests.
    content = _dashboard_get(login, player, club).content.decode()
    assert 'id="dashboard-card-ready"' not in content

    provider = get_provider("ready")
    assert not provider.should_show(
        _provider_request(club, player), club, character, _membership(player, club)
    )

    # Partial endpoint returns 404 when hidden.
    c = login(player)
    resp = c.get(reverse("accounts:dashboard_partial", args=[club.slug, "ready"]))
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# RSVP row
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_rsvp_row_pending_then_done(club, player, character, login):
    session = _upcoming_session(club)
    membership = _membership(player, club)
    detail_url = reverse("play_sessions:session_detail", args=[club.slug, session.pk])

    c = login(player)
    content = c.get(reverse("accounts:player_dashboard", args=[club.slug])).content.decode()
    assert "Answer the RSVP for The Whispering Caves" in content
    assert f'href="{detail_url}"' in content
    assert "To do" in content
    assert "Done" not in content

    # Answering the RSVP marks the row done.
    PlayerRSVP.objects.create(session=session, member=membership, answer="yes")
    content = c.get(reverse("accounts:player_dashboard", args=[club.slug])).content.decode()
    assert "You said Yes" in content
    assert "Done" in content


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_rsvp_row_skipped_for_cancelled_and_started(club, player, character, login):
    _upcoming_session(club, title="Cancelled Cave", days=2, cancelled=True)
    PlaySession.objects.create(
        club=club,
        title="Started Cave",
        starts_at=timezone.now() - timedelta(hours=1),
        ends_at=timezone.now() + timedelta(hours=3),
        cancelled=False,
    )
    content = _dashboard_get(login, player, club).content.decode()
    assert "Answer the RSVP for Cancelled Cave" not in content
    assert "Answer the RSVP for Started Cave" not in content
    # The started session still counts as upcoming, so the card may show.
    assert 'id="dashboard-card-ready"' in content


# ---------------------------------------------------------------------------
# Quests row
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_quests_row(club, player, character, item, give, quest):
    _ended_session(club)  # sets the "since" evidence window
    give(character, item, 2)  # meets the quest requirements

    provider = QuestsDashboardProvider()
    ready = provider.get_context(
        _provider_request(club, player), club, character, _membership(player, club)
    )["ready_quests"]
    assert len(ready) == 1

    result = _ready_result(club, player, character)
    row = next(row for row in result["rows"] if row["key"] == "quests")
    assert row["label"] == f"Turn in {len(ready)} quest"
    assert row["url"] == "#dashboard-card-quests"
    assert row["done"] is False  # no turn-in evidence since the last session

    # Turning the quest in marks the row done.
    QuestCompletion.objects.create(quest=quest, character=character, date=timezone.localdate())
    result = _ready_result(club, player, character)
    row = next(row for row in result["rows"] if row["key"] == "quests")
    assert row["done"] is True


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_quests_row_absent_when_none_ready(club, player, character):
    _ended_session(club)
    result = _ready_result(club, player, character)
    assert all(row["key"] != "quests" for row in result["rows"])


# ---------------------------------------------------------------------------
# Downtime row
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_downtime_row_affordable(club, player, character, downtime_action, downtime_entries):
    downtime_services.award([character], 5, note="test", by=player)
    assert downtime_services.balance(character) >= 1

    result = _ready_result(club, player, character)
    row = next((row for row in result["rows"] if row["key"] == "downtime"), None)
    assert row is not None
    assert row["label"] == "Spend points on a downtime action"
    assert "you can afford" in row["detail"]
    assert row["url"] == "#dashboard-card-downtime"


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_downtime_row_absent_unaffordable(
    club, player, character, downtime_action, downtime_entries
):
    # No downtime points awarded -> balance 0, cost 1 -> not affordable
    result = _ready_result(club, player, character)
    assert all(row["key"] != "downtime" for row in result["rows"])


# ---------------------------------------------------------------------------
# Level-up row
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_level_up_row(club, player, character):
    character.xp = 50000
    character.level = 1
    character.save(update_fields=["xp", "level"])
    result = _ready_result(club, player, character)
    row = next((row for row in result["rows"] if row["key"] == "level_up"), None)
    assert row is not None
    assert row["label"] == "Level up"
    assert row["url"] == reverse("characters:edit", args=[club.slug, character.pk])
    assert row["done"] is False


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_level_up_row_absent_otherwise(club, player, character):
    character.xp = None
    character.save(update_fields=["xp"])
    result = _ready_result(club, player, character)
    assert all(row["key"] != "level_up" for row in result["rows"])


# ---------------------------------------------------------------------------
# Junk row
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_junk_row(club, player, character, item):
    item.retired = False
    item.save(update_fields=["retired"])
    record(
        character,
        "award",
        [Line(item=item, quantity=5)],
        note="test",
        actor=player,
    )
    set_junk(character, item, 3, player)

    assert get_junk_summary(character)["count"] == 1
    result = _ready_result(club, player, character)
    row = next((row for row in result["rows"] if row["key"] == "junk"), None)
    assert row is not None
    assert row["label"] == "Sell 1 junk item"
    assert row["url"] == "#dashboard-card-quick_actions"


# ---------------------------------------------------------------------------
# Starting equipment row
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_starting_equipment_row(club, player, character):
    character.char_class = "Fighter"
    character.save(update_fields=["char_class"])
    StartingEquipmentTemplate.objects.create(club=club, name="Default", is_active=True)

    result = _ready_result(club, player, character)
    row = next((row for row in result["rows"] if row["key"] == "starting_equipment"), None)
    assert row is not None
    assert row["label"] == "Claim starting equipment"
    assert row["url"] == reverse("characters:detail", args=[club.slug, character.pk])


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_starting_equipment_row_absent(club, player, character):
    StartingEquipmentTemplate.objects.create(club=club, name="Default", is_active=True)
    # No class/background -> row absent
    result = _ready_result(club, player, character)
    assert all(row["key"] != "starting_equipment" for row in result["rows"])

    # Claimed -> row absent
    character.char_class = "Fighter"
    character.starting_equipment_claimed = True
    character.save(update_fields=["char_class", "starting_equipment_claimed"])
    result = _ready_result(club, player, character)
    assert all(row["key"] != "starting_equipment" for row in result["rows"])


# ---------------------------------------------------------------------------
# Meter, done state and celebration
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_meter_and_done_text(club, player, character, login):
    _upcoming_session(club)
    PlayerRSVP.objects.create(
        session=PlaySession.objects.get(pk=1),
        member=_membership(player, club),
        answer="yes",
    )
    content = _dashboard_get(login, player, club).content.decode()
    assert "1 of 1 done" in content
    assert 'value="1"' in content
    assert 'max="1"' in content
    assert "Done" in content


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_all_done_celebration_and_escaping(club, player, character, login):
    session = _upcoming_session(club, title="The <b>Whispering</b> Caves")
    PlayerRSVP.objects.create(session=session, member=_membership(player, club), answer="yes")
    content = _dashboard_get(login, player, club).content.decode()
    assert "Ready for The &lt;b&gt;Whispering&lt;/b&gt; Caves" in content
    assert 'class="wm-ready-banner"' in content
    assert 'class="wm-ready-spark"' in content


# ---------------------------------------------------------------------------
# Template and CSS hygiene
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_no_inline_style_and_reduced_motion():
    from pathlib import Path

    template = Path("templates/accounts/_dashboard_ready.html").read_text()
    assert "style=" not in template
    css = Path("static/css/sessions.css").read_text()
    assert "prefers-reduced-motion" in css


# ---------------------------------------------------------------------------
# Query count
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_query_count_no_query_per_row(club, player, character, item, give, quest):
    _ended_session(club)
    _upcoming_session(club)
    give(character, item, 2)
    set_junk(character, item, 2, player)
    downtime_services.award([character], 5, note="test", by=player)
    character.char_class = "Fighter"
    character.save(update_fields=["char_class"])
    StartingEquipmentTemplate.objects.create(club=club, name="Default", is_active=True)

    bound = 40
    with CaptureQueriesContext(connection) as ctx:
        _ready_result(club, player, character)
    assert len(ctx.captured_queries) <= bound, (
        f"too many queries for 3 pending rows: {len(ctx.captured_queries)}"
    )
    # Add a second ready quest to grow the row count without adding per-row queries.
    second = Quest.objects.create(
        club=club, name="Second quest", start_date=timezone.localdate() - timedelta(days=7)
    )
    QuestRequirement.objects.create(quest=second, item=item, quantity=1)
    QuestReward.objects.create(quest=second, coins=10)
    give(character, item, 1)
    with CaptureQueriesContext(connection) as ctx:
        _ready_result(club, player, character)
    assert len(ctx.captured_queries) <= bound, (
        f"too many queries for 6 rows: {len(ctx.captured_queries)}"
    )


# ---------------------------------------------------------------------------
# Partial endpoint
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_dashboard_partial_ready(club, player, character, login):
    _upcoming_session(club)  # card shown
    c = login(player)
    resp = c.get(reverse("accounts:dashboard_partial", args=[club.slug, "ready"]))
    assert resp.status_code == 200

    # Hidden -> 404 for a club with no session and no rows.
    club2 = Club.objects.create(name="Empty", slug="empty")
    user2 = User.objects.create_user("e@example.com", password="pw", display_name="E")
    membership2 = Membership.objects.create(user=user2, club=club2)
    Character.objects.create(club=club2, owner=membership2, name="Eria")
    c.force_login(user2)
    resp = c.get(reverse("accounts:dashboard_partial", args=[club2.slug, "ready"]))
    assert resp.status_code == 404

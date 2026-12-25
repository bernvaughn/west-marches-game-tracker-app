from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from agent_access.services.changes import approve, propose
from player_items.models import PlayerNotice
from quests.models import Quest
from quests.tests.test_manage import _post

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1469")]

TEXT = "New quest on the board: Test quest."


def _notices(user, club):
    return list(PlayerNotice.objects.filter(membership__user=user, club=club))


def _save(client, club, run, item, quest=None, **fields):
    name = "quests:edit" if quest else "quests:create"
    args = [club.slug, *([quest.pk] if quest else [])]
    with run(execute=True):
        return client.post(
            reverse(name, args=args), _post(reqs=[(item, 1)], rews=[{"cp": 5}], **fields)
        )


def test_create_live_notifies_members_not_saver(
    club_admin_client,
    item,
    club,
    club_admin,
    game_master,
    player,
    other_player,
    other_club,
    django_capture_on_commit_callbacks,
):
    gone = Membership.objects.get(user=other_player, club=club)
    gone.deactivated_at = timezone.now()
    gone.save()
    _save(club_admin_client, club, django_capture_on_commit_callbacks, item)
    for user in (player, game_master):
        notices = _notices(user, club)
        assert [n.text for n in notices] == [TEXT]
        assert notices[0].kind == PlayerNotice.Kind.GENERIC
    assert _notices(club_admin, club) == []
    assert _notices(other_player, club) == []
    assert PlayerNotice.objects.exclude(club=club).count() == 0


def test_create_upcoming_sends_nothing(
    club_admin_client, club, player, item, django_capture_on_commit_callbacks
):
    tomorrow = timezone.localdate() + timedelta(days=1)
    _save(club_admin_client, club, django_capture_on_commit_callbacks, item, start_date=tomorrow)
    assert _notices(player, club) == []


def test_edit_live_quest_sends_nothing(
    club_admin_client, club, player, item, django_capture_on_commit_callbacks
):
    quest = Quest.objects.create(club=club, name="Test quest")
    _save(
        club_admin_client,
        club,
        django_capture_on_commit_callbacks,
        item,
        quest=quest,
        description="new text",
    )
    assert _notices(player, club) == []


def test_edit_start_date_to_today_notifies(
    club_admin_client, club, player, item, django_capture_on_commit_callbacks
):
    today = timezone.localdate()
    quest = Quest.objects.create(club=club, name="Test quest", start_date=today + timedelta(days=1))
    _save(
        club_admin_client,
        club,
        django_capture_on_commit_callbacks,
        item,
        quest=quest,
        start_date=today,
    )
    assert [n.text for n in _notices(player, club)] == [TEXT]


def test_edit_held_quest_sends_nothing(
    club_admin_client, club, player, item, django_capture_on_commit_callbacks
):
    quest = Quest.objects.create(club=club, name="Test quest", held_by_goal=True)
    _save(club_admin_client, club, django_capture_on_commit_callbacks, item, quest=quest)
    assert _notices(player, club) == []


def _create_payload(item, **extra):
    return {
        "name": "Test quest",
        "requirements": [{"item_id": item.pk, "quantity": 1}],
        "rewards": [{"coins": 100}],
        **extra,
    }


def test_agent_create_notifies_on_approval_only(
    gm_connection, item, club_admin, player, club, django_capture_on_commit_callbacks
):
    conn, _ = gm_connection
    change, _ = propose(conn, "quest_create", _create_payload(item), idempotency_key="a")
    assert _notices(player, club) == []
    with django_capture_on_commit_callbacks(execute=True):
        approve(change, club_admin)
    assert [n.text for n in _notices(player, club)] == [TEXT]
    assert _notices(club_admin, club) == []


def test_agent_create_upcoming_sends_nothing(
    gm_connection, item, club_admin, player, club, django_capture_on_commit_callbacks
):
    conn, _ = gm_connection
    start = (timezone.localdate() + timedelta(days=3)).isoformat()
    change, _ = propose(
        conn, "quest_create", _create_payload(item, start_date=start), idempotency_key="b"
    )
    with django_capture_on_commit_callbacks(execute=True):
        approve(change, club_admin)
    assert _notices(player, club) == []


def test_agent_update_makes_live_notifies(
    gm_connection, club_admin, player, club, django_capture_on_commit_callbacks
):
    conn, _ = gm_connection
    today = timezone.localdate()
    Quest.objects.create(club=club, name="Test quest", start_date=today + timedelta(days=2))
    change, _ = propose(
        conn,
        "quest_update",
        {"name": "Test quest", "start_date": today.isoformat()},
        idempotency_key="c",
    )
    with django_capture_on_commit_callbacks(execute=True):
        approve(change, club_admin)
    assert [n.text for n in _notices(player, club)] == [TEXT]


def test_agent_update_live_quest_sends_nothing(
    gm_connection, club_admin, player, club, django_capture_on_commit_callbacks
):
    conn, _ = gm_connection
    Quest.objects.create(club=club, name="Test quest")
    change, _ = propose(
        conn,
        "quest_update",
        {"name": "Test quest", "description": "changed"},
        idempotency_key="d",
    )
    with django_capture_on_commit_callbacks(execute=True):
        approve(change, club_admin)
    assert _notices(player, club) == []

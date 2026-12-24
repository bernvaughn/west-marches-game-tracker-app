"""A proposed quest is approved from a readable preview (U1136)."""

import json

import pytest
from django.urls import reverse

from agent_access.models import ProposedChange
from agent_access.services.changes import propose
from quests.models import Quest

pytestmark = [pytest.mark.story("U1136"), pytest.mark.django_db]


def _change(conn, item, name="Herbs", kind="quest_create", payload=None):
    payload = payload or {
        "name": name,
        "description": "Find herbs.",
        "requirements": [{"item_id": item.pk, "quantity": 3}],
        "rewards": [{"coins": 1500}],
    }
    change, _ = propose(conn, kind, dict(payload))
    return change


def _url(name, club, change):
    return reverse(f"agent_access:{name}", args=[club.slug, change.pk])


@pytest.fixture
def change(gm_connection, item):
    return _change(gm_connection[0], item)


def test_page_shows_preview_then_decide_then_fold(change, club, club_admin, login):
    html = login(club_admin).get(_url("change_detail", club, change)).content.decode()
    head, _, rest = html.partition("<details")
    assert "Decide" in head
    assert _url("change_approve", club, change) in head
    assert "item_id" not in head
    assert " cp)" not in head
    assert "15 gp" in head
    assert "Edit before approving" in rest
    assert "Save edits &amp; approve" in rest
    assert '<details class="wm-agent-line-edit">' in html


def test_plain_approve_creates_the_quest(change, club, club_admin, login):
    response = login(club_admin).post(
        _url("change_approve", club, change), {"revision": change.revision}
    )
    assert response.status_code == 302
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED
    quest = Quest.objects.for_club(club).get(name="Herbs")
    assert quest.requirements.count() == 1
    assert quest.rewards.get().coins == 1500


def test_save_edits_and_approve_uses_the_edit(change, club, club_admin, login):
    fields = {
        "revision": change.revision,
        "field_name": "Better herbs",
        "field_description": "Find herbs.",
        "field_requirements": json.dumps(change.payload["requirements"]),
        "field_rewards": '[{"coins": 1500}]',
    }
    response = login(club_admin).post(_url("change_approve", club, change), fields)
    assert response.status_code == 302
    assert Quest.objects.for_club(club).filter(name="Better herbs").exists()


def test_bad_json_reopens_the_fold(change, club, club_admin, login):
    response = login(club_admin).post(
        _url("change_edit", club, change),
        {"revision": change.revision, "field_rewards": "not json"},
    )
    assert response.status_code == 200
    assert '<details class="wm-agent-line-edit" open>' in response.content.decode()


def test_diff_rows_show_gp_only(change, club, club_admin, login):
    html = login(club_admin).get(_url("change_detail", club, change)).content.decode()
    assert "1500 cp" not in html.split("<details")[0]


def test_proposer_sees_no_decide_card_or_fold(change, club, game_master, login):
    html = login(game_master).get(_url("change_detail", club, change)).content.decode()
    assert "Edit before approving" not in html
    assert _url("change_approve", club, change) not in html


def test_other_kinds_keep_today_s_page(gm_connection, club, club_admin, login):
    change, _ = propose(gm_connection[0], "item_create", {"name": "Lamp", "value_cp": 100})
    html = login(club_admin).get(_url("change_detail", club, change)).content.decode()
    assert "Edit before approving" not in html

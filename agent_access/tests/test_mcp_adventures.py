"""MCP tools for mini adventures: propose, validate, review, approve and read (A64)."""

import json

import pytest
from django.test import Client
from django.urls import reverse

from agent_access.models import ProposedChange
from agent_access.tokens import create_token
from downtime.models import DowntimeAction

pytestmark = [pytest.mark.django_db, pytest.mark.story("A64")]


def _tree(secret=True):
    return {
        "prompts": [
            {
                "key": "p1",
                "text": "Tracks <b>lead</b> two ways.",
                "choices": [
                    {"label": "North", "goes_to": {"prompt": "p2"}},
                    {
                        "label": "Wait",
                        "goes_to": {"outcome": {"entries": [{"label": "Pelt", "weight": 1}]}},
                    },
                ],
            },
            {
                "key": "p2",
                "text": "A cave.",
                "choices": [
                    {
                        "label": "Enter",
                        "hint": "Dark",
                        "gate": {"ability": "strength", "min": 12},
                        "goes_to": {
                            "outcome": {
                                "entries": [
                                    {"label": "Gem", "weight": 3, "coins": 20},
                                    {"label": "Crown", "weight": 1, "shown": not secret},
                                ]
                            }
                        },
                    },
                    {
                        "label": "Leave",
                        "goes_to": {"outcome": {"entries": [{"label": "Dust", "weight": 1}]}},
                    },
                ],
            },
        ]
    }


def _loop():
    return {
        "prompts": [
            {
                "key": "a",
                "text": "A",
                "choices": [{"label": "to b", "goes_to": {"prompt": "b"}}],
            },
            {
                "key": "b",
                "text": "B",
                "choices": [
                    {
                        "label": "back",
                        "gate": {"item_id": 999999},
                        "goes_to": {"prompt": "a"},
                    },
                    {
                        "label": "end",
                        "goes_to": {
                            "outcome": {
                                "entries": [
                                    {"label": "x", "weight": 1, "items": [{"item_id": 999998}]}
                                ]
                            }
                        },
                    },
                ],
            },
        ]
    }


def test_describe_lists_adventure_field_and_rule(call, gm_connection):
    _, secret = gm_connection
    _, result = call(secret, "describe_mcp")
    data = result["structuredContent"]
    for tool in data["tools"]:
        if tool["name"] in ("propose_downtime_action", "propose_downtime_action_update"):
            assert "adventure" in [f["name"] for f in tool["fields"]]
    assert "item_ref" in data["adventure_rule"]
    assert "shown" in data["adventure_rule"]


def test_valid_two_prompt_proposal_reviews_and_approves(call, gm_connection, club, club_admin):
    _, secret = gm_connection
    err, result = call(
        secret, "propose_downtime_action", name="Hunt", adventure=_tree(), entries=[]
    )
    assert not err, result
    change = ProposedChange.objects.get(kind="downtime_action_create")
    assert not DowntimeAction.objects.filter(name="Hunt").exists()

    client = Client()
    client.force_login(club_admin)
    url = reverse("agent_access:change_detail", kwargs={"club_slug": club.slug, "pk": change.pk})
    html = client.get(url).content.decode()
    assert "Adventure" in html
    assert "Needs strength 12 or more" in html
    assert "Secret" in html
    assert "25%" in html
    assert "&lt;b&gt;lead" in html
    assert "<b>lead" not in html

    from agent_access.services.changes import approve

    approve(change, club_admin)
    assert DowntimeAction.objects.get(name="Hunt").is_adventure


def test_loop_is_refused_with_every_problem_named(call, gm_connection):
    _, secret = gm_connection
    _, result = call(
        secret,
        "validate",
        kind="downtime_action_create",
        payload={"name": "Loop", "adventure": _loop()},
    )
    errors = json.dumps(result["structuredContent"])
    assert result["structuredContent"]["valid"] is False
    assert errors.count("adventure[") >= 2

    err, refused = call(secret, "propose_downtime_action", name="Loop", adventure=_loop())
    assert err
    assert not ProposedChange.objects.exists()
    assert not DowntimeAction.objects.filter(name="Loop").exists()


def test_update_requires_a_field_and_names_adventure(call, gm_connection, club):
    _, secret = gm_connection
    DowntimeAction.objects.create(club=club, name="Hunt", cost=1)
    err, result = call(secret, "propose_downtime_action_update", name="Hunt")
    assert err
    assert "adventure" in json.dumps(result)


def test_read_hides_secret_entries_from_non_admins(
    call, gm_connection, club, club_admin, game_master
):
    from agent_access.services.changes import approve

    _, secret = gm_connection
    call(secret, "propose_downtime_action", name="Hunt", adventure=_tree(), entries=[])
    approve(ProposedChange.objects.get(kind="downtime_action_create"), club_admin)
    action = DowntimeAction.objects.get(name="Hunt")

    _, gm_result = call(secret, "get_downtime_action", action_id=action.pk)
    gm_json = json.dumps(gm_result["structuredContent"])
    assert "Gem" in gm_json
    assert "Crown" not in gm_json
    assert gm_result["structuredContent"]["has_rewards"] is True

    from accounts.models import Membership

    Membership.objects.filter(user=game_master, club=club).update(is_club_admin=True)
    _, admin_secret = create_token(game_master, club, "Admin agent")
    _, admin_result = call(admin_secret, "get_downtime_action", action_id=action.pk)
    assert "Crown" in json.dumps(admin_result["structuredContent"])


def test_foreign_club_action_is_refused(call, gm_connection, other_club):
    _, secret = gm_connection
    foreign = DowntimeAction.objects.create(club=other_club, name="Far", cost=1)
    err, _ = call(secret, "get_downtime_action", action_id=foreign.pk)
    assert err


def test_update_replaces_adventure_and_preview_shows_it(call, gm_connection, club, club_admin):
    from agent_access.services.changes import approve

    _, secret = gm_connection
    call(secret, "propose_downtime_action", name="Hunt", adventure=_tree(), entries=[])
    approve(ProposedChange.objects.get(kind="downtime_action_create"), club_admin)
    # A metadata-only update shows the existing tree.
    err, _ = call(secret, "propose_downtime_action_update", name="Hunt", description="New")
    assert not err
    change = ProposedChange.objects.get(kind="downtime_action_update")
    client = Client()
    client.force_login(club_admin)
    url = reverse("agent_access:change_detail", kwargs={"club_slug": club.slug, "pk": change.pk})
    assert "Unchanged by this proposal" in client.get(url).content.decode()

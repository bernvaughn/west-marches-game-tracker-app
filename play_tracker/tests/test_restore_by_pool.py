"""Restore a subclass feature by spending from its class pool."""

import pytest
from django.urls import reverse

from accounts.models import Membership
from character_build.models import CharacterChoice
from character_options.models import OptionFeature, Subclass
from play_tracker import actions
from play_tracker.models import PlayCopyChange
from play_tracker.tests import factories
from play_tracker.tracker import Box

pytestmark = [pytest.mark.django_db, pytest.mark.story("U796")]

COST = {"kind": "resource", "resource": "sorcery_points", "amount": 5}
JSON = {"HTTP_ACCEPT": "application/json"}


def _payers(boxes, use, state):
    return [b for b in actions.candidates(boxes, use) if actions.can_pay(use, b, state)]


def test_payers_require_matching_pool_and_enough_left():
    use = Box(
        "feature-use",
        "feature_use",
        "Use",
        6,
        "long",
        "features",
        resource="sorcery_points",
        restore_with=COST,
    )
    enough = Box(
        "feature-enough",
        "feature_use",
        "Font of Magic",
        6,
        "long",
        "features",
        resource="sorcery_points",
    )
    short = Box(
        "feature-short",
        "feature_use",
        "Small pool",
        4,
        "long",
        "features",
        resource="sorcery_points",
    )
    wrong = Box(
        "feature-wrong", "feature_use", "Focus", 6, "long", "features", resource="focus_points"
    )
    state = {"spent": {enough.key: 1}}
    assert _payers([use, enough, short, wrong], use, state) == [enough]


@pytest.fixture
def pool_copy(club, player):
    hero = factories.wizard(club, Membership.objects.get(user=player, club=club))
    cls = hero.class_option
    subclass = Subclass.objects.create(
        club=club, character_class=cls, name="Clockwork", edition=hero.rules_edition
    )
    slot = OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="Subclass",
        level=3,
        edition=hero.rules_edition,
        choice_kind="subclass",
        choice_count=1,
    )
    CharacterChoice.objects.create(character=hero, feature=slot, subclass=subclass)
    feature = OptionFeature.objects.create(
        club=club,
        subclass=subclass,
        name="Trance of Order",
        level=3,
        edition=hero.rules_edition,
        uses_kind="fixed",
        uses_count=1,
        recharge="long",
        restore_with=COST,
    )
    pool = OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="Font of Magic",
        level=2,
        edition=hero.rules_edition,
        uses_kind="table",
        recharge="long",
        resource="sorcery_points",
        level_table={"columns": ["Points"], "rows": [{"level": 5, "values": ["5"]}]},
    )
    return factories.make_play_copy(hero), f"feature-{feature.pk}", f"feature-{pool.pk}"


def test_page_offers_pool_and_trade_and_undo_update_both_boxes(login, player, club, pool_copy):
    copy, use, pool = pool_copy
    urls = [
        reverse(f"play_tracker:{view}", args=[club.slug, copy.pk])
        for view in ("play_copy", "act", "undo")
    ]
    page, act, undo = urls
    client = login(player)
    assert client.post(act, {"op": "spend", "box": use}, **JSON).status_code == 200
    response = client.get(page)
    assert response.status_code == 200
    html = response.content.decode()
    assert (
        f'<option value="{pool}" data-pc-cost-count="5" data-pc-cost-amount="5">'
        "5 Sorcery Points (Font of Magic)</option>" in html
    )
    assert "data-pc-trade hidden" not in html

    data = {"op": "trade", "box": use, "cost": pool, "amount": 1}
    response = client.post(act, data, **JSON)
    assert response.status_code == 200
    result = response.json()
    assert (result["left"][use], result["left"][pool]) == (1, 0)
    summary = "Trance of Order: restored, spent 5 Sorcery Points from Font of Magic"
    assert summary in result["announce"]
    assert PlayCopyChange.objects.get(play_copy=copy, kind="restore").summary == summary

    result = client.post(undo, **JSON).json()
    assert (result["left"][use], result["left"][pool]) == (0, 5)
    assert client.post(act, {"op": "spend", "box": pool}, **JSON).status_code == 200
    html = client.get(page).content.decode()
    assert "data-pc-trade hidden" in html
    assert (
        f'<option value="{pool}" data-pc-cost-count="5" data-pc-cost-amount="5" disabled hidden>'
        in html
    )
    assert client.post(act, data, **JSON).status_code == 400
    assert PlayCopyChange.objects.filter(play_copy=copy, kind="restore").count() == 1

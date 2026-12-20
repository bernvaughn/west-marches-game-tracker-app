"""Contract tests for play_tracker: the reader, models, service, access and page frames."""

import pytest
from django.urls import reverse

from accounts.models import Membership
from core import request_memo
from play_tracker import access, services
from play_tracker import state as state_mod
from play_tracker.models import PlayCopyChange
from play_tracker.panel_play import context as panel_context
from play_tracker.tests import factories
from play_tracker.tracker import Tracker, snapshot, tracker_for

pytestmark = pytest.mark.django_db

K = PlayCopyChange.Kind


@pytest.fixture
def owner_m(club, player):
    return Membership.objects.get(user=player, club=club)


@pytest.fixture
def wiz(club, owner_m):
    return factories.wizard(club, owner_m)


def _keys(tracker):
    return [b.key for b in tracker.boxes]


@pytest.mark.story("U758")
def test_wizard_tracker_has_hit_dice_and_slots(wiz):
    tracker = tracker_for(wiz)
    keys = _keys(tracker)
    assert keys[0] == "hd-d8"
    assert [k for k in keys if k.startswith("slot-")] == ["slot-1", "slot-2", "slot-3"]
    assert "pact" not in keys
    assert tracker.edition == "2024"
    assert tracker.header["name"] == wiz.name


@pytest.mark.story("U758")
def test_warlock_tracker_has_pact_box(club, owner_m):
    tracker = tracker_for(factories.warlock(club, owner_m))
    pact = [b for b in tracker.boxes if b.key == "pact"]
    assert len(pact) == 1 and pact[0].recharge == "short" and "Pact Magic" in pact[0].label


@pytest.mark.story("U758")
def test_plain_character_has_no_spell_item_or_use_boxes(character):
    assert [b.kind for b in tracker_for(character).boxes] == []


@pytest.mark.story("U758")
@pytest.mark.story("U796")
def test_feature_uses_sort_by_recharge(wiz):
    factories.features_for_each_recharge(wiz)
    boxes = [b for b in tracker_for(wiz).boxes if b.kind == "feature_use"]
    assert [b.recharge for b in boxes] == [
        "short",
        "short_or_long",
        "short_one",
        "long",
        "dawn",
        "",
    ]


@pytest.mark.story("U758")
def test_held_potion_is_an_item_box(club, wiz):
    item = factories.potion(club, wiz, quantity=3)
    boxes = [b for b in tracker_for(wiz).boxes if b.kind == "item_use"]
    assert [(b.key, b.count, b.item_id) for b in boxes] == [(f"item-{item.pk}", 3, item.pk)]


@pytest.mark.story("U758")
def test_snapshot_round_trips(club, wiz):
    factories.potion(club, wiz)
    tracker = tracker_for(wiz)
    data = snapshot(tracker)
    assert data["version"] == 1
    assert Tracker.from_snapshot(data) == tracker


@pytest.mark.story("U758")
def test_item_rows_are_one_memoised_read(club, wiz, django_assert_num_queries):
    factories.potion(club, wiz)
    token = request_memo._store.set({})
    try:
        tracker_for(wiz)
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        with CaptureQueriesContext(connection) as ctx:
            tracker_for(wiz)
        assert ctx.captured_queries == []
    finally:
        request_memo._store.reset(token)


@pytest.mark.story("U758")
def test_clean_clamps_state(wiz):
    snap = {**snapshot(tracker_for(wiz)), "max_hp": 31}
    dirty = {
        "hp": 999,
        "temp_hp": -4,
        "death": {"success": 9, "fail": -1},
        "spent": {"hd-d8": 99, "zz": 1},
    }
    cleaned = state_mod.clean(dirty, snap)
    assert cleaned["hp"] == 31 and cleaned["temp_hp"] == 0
    assert cleaned["death"] == {"success": 3, "fail": 0}
    assert cleaned["spent"] == {"hd-d8": 5}
    assert dirty["hp"] == 999


@pytest.mark.story("U758")
def test_apply_change_writes_a_row(wiz, owner_m):
    copy = factories.make_play_copy(wiz)

    def spend(state):
        state["spent"]["slot-1"] = 1
        return state

    change = services.apply_change(
        copy, by=owner_m, kind=K.SPEND, box_key="slot-1", summary="Spent a slot", mutate=spend
    )
    copy.refresh_from_db()
    assert copy.state["spent"] == {"slot-1": 1}
    assert change.before["spent"] == {} and change.after["spent"] == {"slot-1": 1}
    assert PlayCopyChange.objects.filter(play_copy=copy).count() == 1


@pytest.mark.story("U758")
def test_repeated_undo_walks_back(wiz, owner_m):
    copy = factories.make_play_copy(wiz)
    for n in (1, 2):
        services.apply_change(
            copy,
            by=owner_m,
            kind=K.SPEND,
            box_key="slot-1",
            summary=f"Spent {n}",
            mutate=lambda s, n=n: {**s, "spent": {"slot-1": n}},
        )
    first = services.undo_last(copy, by=owner_m)
    assert first.kind == K.UNDO and first.summary == "Undo: Spent 2"
    assert first.undoes.summary == "Spent 2"
    copy.refresh_from_db()
    assert copy.state["spent"] == {"slot-1": 1}
    services.undo_last(copy, by=owner_m)
    copy.refresh_from_db()
    assert copy.state["spent"] == {}
    assert services.undo_last(copy, by=owner_m) is None


@pytest.mark.story("U758")
def test_deleted_copy_refuses_changes(wiz, owner_m):
    copy = factories.make_play_copy(wiz)
    copy.soft_delete()
    with pytest.raises(services.ReadOnlyCopy):
        services.apply_change(copy, by=owner_m, kind=K.HP, box_key="", summary="x", mutate=dict)
    with pytest.raises(services.ReadOnlyCopy):
        services.undo_last(copy, by=owner_m)


@pytest.mark.story("U758")
def test_character_that_cannot_act_refuses_changes(wiz, owner_m):
    copy = factories.make_play_copy(wiz)
    from django.utils import timezone

    wiz.died_on = timezone.localdate()
    wiz.save()
    with pytest.raises(services.ReadOnlyCopy):
        services.apply_change(copy, by=owner_m, kind=K.HP, box_key="", summary="x", mutate=dict)


@pytest.mark.story("U758")
def test_play_copy_page_access(club, wiz, login, player, game_master, club_admin, other_player):
    copy = factories.make_play_copy(wiz)
    url = reverse("play_tracker:play_copy", args=[club.slug, copy.pk])
    for user in (player, game_master, club_admin):
        response = login(user).get(url)
        assert response.status_code == 200
        assert response.context["can_track"] is True
        assert response.context["left"]["hd-d8"] == 5
    assert login(other_player).get(url).status_code == 404


@pytest.mark.story("U758")
def test_deleted_copy_page_is_404(club, wiz, login, player):
    copy = factories.make_play_copy(wiz)
    copy.soft_delete()
    url = reverse("play_tracker:play_copy", args=[club.slug, copy.pk])
    assert login(player).get(url).status_code == 404


@pytest.mark.story("U758")
def test_access_helpers(wiz, player, other_player):
    copy = factories.make_play_copy(wiz)
    assert access.can_view(player, copy) and access.can_track(player, copy)
    assert not access.can_view(other_player, copy)


@pytest.mark.story("U758")
def test_every_url_name_exists(club):
    names = [
        ("table_sheet", [1]), ("table_sheets", []), ("table_sheets_print", []), ("start", [1]),
        ("list", [1]), ("play_copy", [1]), ("act", [1]), ("undo", [1]), ("rest", [1]),
        ("notes", [1]), ("rename", [1]), ("delete", [1]),
    ]  # fmt: skip
    for name, args in names:
        assert reverse(f"play_tracker:{name}", args=[club.slug, *args])


@pytest.mark.story("U758")
def test_sheet_panel_lists_newest_five(club, wiz, login, player, django_assert_num_queries):
    for _ in range(6):
        factories.make_play_copy(wiz)
    from types import SimpleNamespace

    request = SimpleNamespace(user=player)
    with django_assert_num_queries(1):
        ctx = panel_context(request, wiz)
    assert len(ctx["copies"]) == 5 and ctx["newest"] == ctx["copies"][0]
    assert ctx["can_start"] is True
    response = login(player).get(reverse("characters:detail", args=[club.slug, wiz.pk]))
    assert b"sheet-play" in response.content


@pytest.mark.story("U758")
def test_other_player_does_not_see_play_section(club, wiz, login, other_player):
    response = login(other_player).get(reverse("characters:detail", args=[club.slug, wiz.pk]))
    assert b"sheet-play" not in response.content


@pytest.mark.story("U758")
def test_display_name_default(wiz):
    copy = factories.make_play_copy(wiz)
    assert copy.display_name.startswith("Play copy, ")
    copy.name = "Mine"
    assert copy.display_name == "Mine"


@pytest.mark.story("U758")
def test_clean_has_no_top_without_max_hp(wiz):
    snap = snapshot(tracker_for(wiz))
    assert snap["max_hp"] is None
    assert state_mod.clean({"hp": 999}, snap)["hp"] == 999
    assert state_mod.full_state(snap)["hp"] == 0

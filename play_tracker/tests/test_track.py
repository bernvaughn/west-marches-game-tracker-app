"""Tap to track: pure actions, the act and undo views, access and the page."""

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from ledger.models import LedgerEntry
from ledger.services import item_quantities
from play_tracker import actions
from play_tracker.models import PlayCopyChange
from play_tracker.tests import factories
from play_tracker.tracker import tracker_for

pytestmark = pytest.mark.django_db

JSON = {"HTTP_ACCEPT": "application/json"}


def _state(hp=20, temp=0, ds=0, df=0, spent=None):
    return {"hp": hp, "temp_hp": temp, "death": {"success": ds, "fail": df}, "spent": spent or {}}


@pytest.fixture
def wiz(club, player):
    return factories.wizard(club, Membership.objects.get(user=player, club=club))


@pytest.fixture
def copy(wiz):
    return factories.make_play_copy(wiz)


def _act(login, user, club, copy, **data):
    url = reverse("play_tracker:act", args=[club.slug, copy.pk])
    return login(user).post(url, data, **JSON)


def _rows(copy):
    return list(PlayCopyChange.objects.filter(play_copy=copy).order_by("id"))


# Actions


@pytest.mark.story("U764")
def test_damage_takes_temp_first_and_floors_at_zero():
    assert actions.damage(_state(20, 5), 8) == _state(17, 0)
    assert actions.damage(_state(3), 50)["hp"] == 0


@pytest.mark.story("U764")
def test_heal_stops_at_max_and_has_no_top_without_max():
    assert actions.heal(_state(20), 50, 31)["hp"] == 31
    assert actions.heal(_state(20), 50, None)["hp"] == 70


@pytest.mark.story("U764")
def test_temp_replaces_and_input_is_not_changed():
    state = _state(20, 5)
    assert actions.set_temp(state, 3)["temp_hp"] == 3
    assert state["temp_hp"] == 5


@pytest.mark.story("U764")
def test_heal_above_zero_clears_death_saves():
    assert actions.heal(_state(0, ds=2, df=1), 4, 31)["death"] == {"success": 0, "fail": 0}
    assert actions.damage(_state(0, ds=2), 4)["death"]["success"] == 2


@pytest.mark.story("U764")
def test_spend_restore_limits_and_death_range():
    state = _state()
    for _ in range(5):
        state = actions.spend(state, "slot-1", 4)
    assert state["spent"] == {"slot-1": 4}
    for _ in range(5):
        state = actions.restore(state, "slot-1")
    assert state["spent"] == {}
    for _ in range(5):
        state = actions.death_mark(state, "fail")
    assert state["death"]["fail"] == 3
    for _ in range(5):
        state = actions.death_clear(state, "fail")
    assert state["death"]["fail"] == 0


# Views


@pytest.mark.story("U764")
def test_json_damage_saves_one_row(club, copy, login, player):
    copy.state = _state(31)
    copy.save()
    response = _act(login, player, club, copy, op="damage", amount="7")
    assert response.status_code == 200
    data = response.json()
    assert data["state"]["hp"] == 24 and data["max_hp"] == copy.snapshot["max_hp"]
    assert "HP 24" in data["announce"]
    rows = _rows(copy)
    assert [r.kind for r in rows] == ["hp"] and rows[0].summary == "Damage 7"


@pytest.mark.story("U764")
def test_plain_post_redirects_to_page(club, copy, login, player):
    url = reverse("play_tracker:act", args=[club.slug, copy.pk])
    response = login(player).post(url, {"op": "spend", "box": "slot-1"})
    assert response.status_code == 302
    assert response["Location"].endswith("#pc-box-slot-1")
    assert str(copy.pk) in response["Location"]


@pytest.mark.story("U764")
def test_spend_then_restore_slot(club, copy, login, player):
    assert _act(login, player, club, copy, op="spend", box="slot-1").json()["left"]["slot-1"] == 3
    assert _act(login, player, club, copy, op="restore", box="slot-1").json()["left"]["slot-1"] == 4
    assert [r.kind for r in _rows(copy)] == ["spend", "restore"]


@pytest.mark.story("U764")
def test_no_op_writes_no_row(club, copy, login, player):
    copy.snapshot = {**copy.snapshot, "max_hp": 31}
    copy.state = _state(31)
    copy.save()
    assert _act(login, player, club, copy, op="restore", box="slot-1").status_code == 200
    assert _act(login, player, club, copy, op="heal", amount="3").status_code == 200
    assert _rows(copy) == []


@pytest.mark.story("U764")
def test_bad_input_is_400(club, copy, login, player):
    for data in (
        {"op": "nope"},
        {"op": "spend", "box": "zz"},
        {"op": "damage", "amount": "abc"},
        {"op": "damage", "amount": "10000"},
        {"op": "death_mark", "which": "x"},
    ):
        assert _act(login, player, club, copy, **data).status_code == 400
    assert _rows(copy) == []


@pytest.mark.story("U764")
def test_get_is_405(club, copy, login, player):
    url = reverse("play_tracker:act", args=[club.slug, copy.pk])
    assert login(player).get(url).status_code == 405


@pytest.mark.story("U764")
def test_death_save_mark(club, copy, login, player):
    copy.state = _state(0)
    copy.save()
    data = _act(login, player, club, copy, op="death_mark", which="success").json()
    assert data["state"]["death"]["success"] == 1


@pytest.mark.story("U764")
def test_access(club, copy, login, game_master, club_admin, other_player):
    assert _act(login, other_player, club, copy, op="spend", box="slot-1").status_code == 404
    assert _act(login, game_master, club, copy, op="spend", box="slot-1").status_code == 200
    assert _act(login, club_admin, club, copy, op="spend", box="slot-1").status_code == 200


@pytest.mark.story("U764")
def test_dead_or_deleted_copy(club, copy, wiz, login, player):
    wiz.died_on = timezone.localdate()
    wiz.save()
    assert _act(login, player, club, copy, op="spend", box="slot-1").status_code == 409
    wiz.died_on = None
    wiz.save()
    copy.soft_delete()
    assert _act(login, player, club, copy, op="spend", box="slot-1").status_code == 404


# Undo


@pytest.mark.story("U765")
def test_undo_walks_back_then_says_nothing(club, copy, login, player):
    _act(login, player, club, copy, op="spend", box="slot-1")
    _act(login, player, club, copy, op="spend", box="slot-1")
    url = reverse("play_tracker:undo", args=[club.slug, copy.pk])
    client = login(player)
    assert client.post(url, **JSON).json()["left"]["slot-1"] == 3
    assert client.post(url, **JSON).json()["left"]["slot-1"] == 4
    count = len(_rows(copy))
    data = client.post(url, **JSON).json()
    assert data["announce"] == "Nothing to undo."
    assert len(_rows(copy)) == count


@pytest.mark.story("U765")
def test_undo_plain_post_redirects(club, copy, login, player):
    url = reverse("play_tracker:undo", args=[club.slug, copy.pk])
    assert login(player).post(url).status_code == 302


# Real sheet and page


@pytest.mark.story("U764")
def test_real_sheet_is_untouched(club, wiz, login, player):
    item = factories.potion(club, wiz, quantity=2)
    copy = factories.make_play_copy(wiz)
    before = (tracker_for(wiz).max_hp, item_quantities(wiz), LedgerEntry.objects.count())
    _act(login, player, club, copy, op="damage", amount="4")
    _act(login, player, club, copy, op="spend", box=f"item-{item.pk}")
    assert (tracker_for(wiz).max_hp, item_quantities(wiz), LedgerEntry.objects.count()) == before


@pytest.mark.story("U764")
def test_page_circles_and_consume_link(club, wiz, login, player, game_master):
    item = factories.potion(club, wiz)
    copy = factories.make_play_copy(wiz)
    url = reverse("play_tracker:play_copy", args=[club.slug, copy.pk])
    html = login(player).get(url).content.decode()
    assert 'aria-label="1st-level slot 1 of 4, ready"' in html
    assert 'aria-pressed="false"' in html
    consume = reverse("characters:player_consume", args=[club.slug, wiz.pk, item.pk])
    assert consume in html
    assert consume not in login(game_master).get(url).content.decode()


@pytest.mark.story("U764")
def test_read_only_copy_renders_disabled(club, copy, wiz, login, player):
    wiz.died_on = timezone.localdate()
    wiz.save()
    url = reverse("play_tracker:play_copy", args=[club.slug, copy.pk])
    html = login(player).get(url).content.decode()
    assert 'value="damage" class="btn btn-outline-secondary wm-pc-hp-btn" disabled' in html


@pytest.mark.story("U764")
def test_hp_buttons_show_words(club, copy, login, player):
    url = reverse("play_tracker:play_copy", args=[club.slug, copy.pk])
    html = login(player).get(url).content.decode()
    assert '<span aria-hidden="true">&minus;</span> Damage</button>' in html
    assert '<span aria-hidden="true">+</span> Heal</button>' in html
    assert 'aria-label="Damage"' not in html


@pytest.mark.story("U765")
def test_live_line_is_on_screen(club, copy, login, player):
    url = reverse("play_tracker:play_copy", args=[club.slug, copy.pk])
    html = login(player).get(url).content.decode()
    assert html.count("data-pc-live") == 1
    assert html.index("data-pc-live") < html.index('id="pc-tab-track-panel"')
    tag = html[html.index("data-pc-live") - 120 :]
    assert "visually-hidden" not in tag.split("</p>")[0]


@pytest.mark.story("U764")
def test_rests_and_notes_use_box_title(club, copy, login, player):
    url = reverse("play_tracker:play_copy", args=[club.slug, copy.pk])
    html = login(player).get(url).content.decode()
    assert '<h3 class="wm-sheet-box-title" id="pc-rests-heading">' in html
    assert '<h3 id="pc-notes-title" class="wm-sheet-box-title">' in html


@pytest.mark.story("U765")
def test_undo_after_long_rest_says_undone(club, copy, login, player):
    rest = reverse("play_tracker:rest", args=[club.slug, copy.pk])
    client = login(player)
    client.post(rest, {"rest": "long"})
    url = reverse("play_tracker:undo", args=[club.slug, copy.pk])
    assert client.post(url, **JSON).json()["announce"].startswith("Undone: Long rest")


@pytest.mark.story("U765")
def test_plain_undo_after_plain_rest_has_no_bare_rest_message(club, copy, login, player):
    rest = reverse("play_tracker:rest", args=[club.slug, copy.pk])
    client = login(player)
    client.post(rest, {"rest": "long"}, follow=True)
    url = reverse("play_tracker:undo", args=[club.slug, copy.pk])
    response = client.post(url, follow=True)
    texts = [str(m) for m in response.context["messages"]]
    assert any(t.startswith("Undone: ") for t in texts)
    assert not any(t.startswith("Long rest") for t in texts)

"""Rest views, with real characters."""

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from play_tracker import services
from play_tracker.models import PlayCopyChange
from play_tracker.tests import factories
from spells.tests import factories as spell_factories

pytestmark = pytest.mark.django_db

K = PlayCopyChange.Kind


@pytest.fixture
def owner_m(club, player):
    return Membership.objects.get(user=player, club=club)


def _url(club, copy):
    return reverse("play_tracker:rest", args=[club.slug, copy.pk])


def _page(club, copy):
    return reverse("play_tracker:play_copy", args=[club.slug, copy.pk])


def _spend(copy, owner_m, spent):
    services.apply_change(
        copy,
        by=owner_m,
        kind=K.HP,
        box_key="",
        summary="x",
        mutate=lambda s: {**s, "spent": spent, "hp": 1},
    )
    copy.refresh_from_db()


@pytest.mark.story("U766")
@pytest.mark.parametrize(("edition", "left"), [("2014", 2), ("2024", 5)])
def test_long_rest_hit_dice_by_edition(club, owner_m, login, player, edition, left):
    copy = factories.make_play_copy(factories.wizard(club, owner_m, edition=edition))
    _spend(copy, owner_m, {"hd-d8": 5})
    response = login(player).post(_url(club, copy), {"rest": "long"})
    assert response.status_code == 302
    copy.refresh_from_db()
    assert 5 - copy.state["spent"].get("hd-d8", 0) == left
    change = copy.changes.first()
    assert change.kind == K.LONG_REST


@pytest.mark.story("U766")
def test_multiclass_short_rest_spends_both_sizes_and_undo(club, owner_m, login, player):
    wiz_cls = spell_factories.wizard_class(club)
    lock_cls = spell_factories.warlock_class(club)
    lock_cls.hit_die = 6
    lock_cls.save()
    character = spell_factories.caster(club, owner_m, [(wiz_cls, 3), (lock_cls, 2)])
    copy = factories.make_play_copy(character)
    before = dict(copy.state)
    response = login(player).post(
        _url(club, copy), {"rest": "short", "dice-hd-d8": "2", "dice-hd-d6": "1", "hp": "4"}
    )
    assert response.status_code == 302
    copy.refresh_from_db()
    assert copy.state["spent"]["hd-d8"] == 2 and copy.state["spent"]["hd-d6"] == 1
    assert copy.changes.count() == 1
    assert copy.changes.first().kind == K.SHORT_REST
    services.undo_last(copy, by=owner_m)
    copy.refresh_from_db()
    assert copy.state == before


@pytest.mark.story("U766")
def test_new_day_needs_a_dawn_feature(club, owner_m, login, player):
    wiz = factories.wizard(club, owner_m)
    copy = factories.make_play_copy(wiz)
    client = login(player)
    assert client.post(_url(club, copy), {"rest": "new_day"}).status_code == 400
    assert b"New day" not in client.get(_page(club, copy)).content
    factories.feature_with_uses(wiz, "dawn")
    copy = factories.make_play_copy(wiz)
    assert b"New day" in client.get(_page(club, copy)).content
    assert client.post(_url(club, copy), {"rest": "new_day"}).status_code == 302
    assert copy.changes.first().kind == K.NEW_DAY


@pytest.mark.story("U766")
def test_guards(club, owner_m, login, player, other_player):
    wiz = factories.wizard(club, owner_m)
    copy = factories.make_play_copy(wiz)
    client = login(player)
    assert client.get(_url(club, copy)).status_code == 405
    assert client.post(_url(club, copy), {"rest": "nap"}).status_code == 400
    assert login(other_player).post(_url(club, copy), {"rest": "long"}).status_code == 404
    wiz.died_on = timezone.localdate()
    wiz.save()
    assert login(player).post(_url(club, copy), {"rest": "long"}).status_code == 403


@pytest.mark.story("U766")
def test_page_has_confirm_and_inline_form(club, owner_m, login, player):
    copy = factories.make_play_copy(factories.wizard(club, owner_m))
    client = login(player)
    html = client.get(_page(club, copy)).content.decode()
    assert "Short rest" in html and "Long rest" in html
    assert "data-bs-target" in html and "onclick" not in html.split("Rests", 1)[1]
    assert 'name="dice-hd-d8"' in html
    inline = client.get(_page(club, copy) + "?rest=long").content.decode()
    assert 'id="pc-rest-long"' in inline
    assert 'id="pc-rest-short"' not in inline


@pytest.mark.story("U797")
def test_short_rest_restores_one_feature_use(club, owner_m, login, player):
    wizard = factories.wizard(club, owner_m)
    feature = factories.feature_with_uses(wizard, "short_one", count=3)
    copy = factories.make_play_copy(wizard)
    key = f"feature-{feature.pk}"
    _spend(copy, owner_m, {key: 2})

    response = login(player).post(_url(club, copy), {"rest": "short"})

    assert response.status_code == 302
    copy.refresh_from_db()
    assert copy.state["spent"][key] == 1


@pytest.mark.story("U766")
@pytest.mark.parametrize("which", ["short", "long"])
def test_json_rest_returns_payload(club, owner_m, login, player, which):
    copy = factories.make_play_copy(factories.wizard(club, owner_m))
    _spend(copy, owner_m, {"hd-d8": 1})
    response = login(player).post(_url(club, copy), {"rest": which}, HTTP_ACCEPT="application/json")
    assert response.status_code == 200
    data = response.json()
    assert data["state"]["hp"] == copy.state["hp"] or data["state"]["hp"] > 0
    assert data["announce"].startswith("Long rest" if which == "long" else "Short rest")
    assert set(data) >= {"state", "left", "max_hp", "announce"}


@pytest.mark.story("U766")
def test_plain_rest_redirects_to_hp(club, owner_m, login, player):
    copy = factories.make_play_copy(factories.wizard(club, owner_m))
    response = login(player).post(_url(club, copy), {"rest": "long"})
    assert response.status_code == 302
    assert response["Location"] == _page(club, copy) + "#pc-hp"

"""Feature text and spell details on the play copy, read live."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from accounts.models import Membership
from character_options.models import OptionFeature
from play_tracker.models import PlayCopy
from play_tracker.tests import factories
from spells.models import CharacterSpell, Spell
from spells.tests import factories as spell_factories

pytestmark = [pytest.mark.django_db, pytest.mark.story("U845")]


def _feature(wiz, name, text, **kw):
    return OptionFeature.objects.create(
        club=wiz.club,
        character_class=wiz.class_option,
        name=name,
        level=1,
        edition=wiz.rules_edition,
        description=text,
        **kw,
    )


def _pick(wiz, spell):
    return CharacterSpell.objects.create(
        character=wiz,
        spell=spell,
        source_key=f"class-{wiz.class_option.pk}",
        list="spell",
    )


@pytest.fixture
def wiz(club, player):
    return factories.wizard(club, Membership.objects.get(user=player, club=club))


def _html(login, player, club, copy, tab):
    url = reverse("play_tracker:play_copy", args=[club.slug, copy.pk])
    return login(player).get(url + f"?tab={tab}").content.decode()


def test_features_tab_lists_features_with_text(login, player, club, wiz):
    _feature(wiz, "Arcane Recovery", "Regain slots on a short rest.")
    copy = factories.make_play_copy(wiz)
    html = _html(login, player, club, copy, "features")
    assert "Arcane Recovery" in html
    assert "Regain slots on a short rest." in html
    assert "<details" in html


def test_spells_tab_shows_details(login, player, club, wiz):
    fb = spell_factories.fireball(club, description="A bright streak flashes.")
    _pick(wiz, fb)
    copy = factories.make_play_copy(wiz)
    html = _html(login, player, club, copy, "spells")
    for text in ("Action", "150 feet", "bat guano", "Instantaneous", "A bright streak flashes."):
        assert text in html


def test_archived_feature_and_spell_keep_name_without_text(login, player, club, wiz):
    feature = _feature(wiz, "Arcane Recovery", "Secret feature text.")
    fb = spell_factories.fireball(club, description="Secret spell text.")
    _pick(wiz, fb)
    copy = factories.make_play_copy(wiz)
    OptionFeature.objects.filter(pk=feature.pk).update(is_active=False)
    type(fb).objects.filter(pk=fb.pk).update(is_active=False)
    html = _html(login, player, club, copy, "features")
    assert "Arcane Recovery" in html
    assert "Secret feature text." not in html
    assert "Fireball" in html
    assert "Secret spell text." not in html


def test_old_snapshot_falls_back_to_active_features(login, player, club, wiz):
    _feature(wiz, "Arcane Recovery", "Regain slots.")
    copy = factories.make_play_copy(wiz)
    snap = copy.snapshot
    del snap["reference"]["active_features"]
    PlayCopy.objects.filter(pk=copy.pk).update(snapshot=snap)
    html = _html(login, player, club, copy, "features")
    assert "Arcane Recovery" in html
    assert "Regain slots." in html


def _queries(login, player, club, copy):
    client = login(player)
    url = reverse("play_tracker:play_copy", args=[club.slug, copy.pk])
    client.get(url)
    with CaptureQueriesContext(connection) as ctx:
        assert client.get(url).status_code == 200
    return len(ctx)


def test_query_count_is_fixed(login, player, club, wiz):
    _feature(wiz, "One", "Text one.")
    _pick(wiz, spell_factories.fireball(club, description="x"))
    few = _queries(login, player, club, factories.make_play_copy(wiz))
    for i in range(4):
        _feature(wiz, f"More {i}", "Text.")
        _pick(
            wiz,
            Spell.objects.create(club=club, name=f"Bolt {i}", level=1, description="Text."),
        )
    many = _queries(login, player, club, factories.make_play_copy(wiz))
    assert many == few

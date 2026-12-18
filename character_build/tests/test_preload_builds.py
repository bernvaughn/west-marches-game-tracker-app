"""Tests for preload_builds: it seeds the same builds as load_build in fixed queries."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from accounts.models import Club, Membership, User
from character_build import build
from character_build.models import CharacterChoice, NumberAdjustment, ProficiencyMark
from character_options.effects import normalize
from character_options.models import (
    CharacterClass,
    Feat,
    OptionFeature,
    Subclass,
)
from core import request_memo
from player_characters.models import Character, CharacterAddedClass

pytestmark = [pytest.mark.django_db, pytest.mark.story("U717")]


@pytest.fixture
def memo():
    token = request_memo._store.set({})
    yield
    request_memo._store.reset(token)


def _club(slug, edition="2024"):
    club = Club.objects.create(name=slug, slug=slug, timezone="UTC")
    if hasattr(club, "rules_edition"):
        club.rules_edition = edition
        club.save()
    return club


def _world(club):
    owner = Membership.objects.create(
        user=User.objects.create_user(email=f"{club.slug}@t.com", password="pass12345678"),
        club=club,
    )
    fighter = CharacterClass.objects.create(club=club, name="Fighter")
    wizard = CharacterClass.objects.create(club=club, name="Wizard")
    sub = Subclass.objects.create(club=club, character_class=fighter, name="Champion")
    slot = OptionFeature.objects.create(
        club=club,
        character_class=fighter,
        name="Feat slot",
        level=1,
        choice_kind="feat",
        choice_count=1,
    )
    sub_slot = OptionFeature.objects.create(
        club=club,
        character_class=fighter,
        name="Archetype",
        level=1,
        choice_kind="subclass",
    )
    OptionFeature.objects.create(
        club=club,
        character_class=wizard,
        name="Arcane",
        level=1,
        effects=normalize([{"target": "initiative", "amount": "advantage"}]),
    )
    OptionFeature.objects.create(
        club=club,
        subclass=sub,
        name="Improved Critical",
        level=1,
    )
    feat = Feat.objects.create(club=club, name="Tough")
    return owner, fighter, wizard, sub, slot, sub_slot, feat


def _characters(club):
    owner, fighter, wizard, sub, slot, sub_slot, feat = _world(club)
    out = []
    for i in range(3):
        c = Character.objects.create(
            club=club,
            owner=owner,
            name=f"{club.slug}-{i}",
            level=4,
            class_option=fighter,
            char_class="Fighter",
            dexterity=12,
        )
        out.append(c)
    CharacterChoice.objects.create(character=out[0], feature=slot, slot=0, feat=feat)
    CharacterChoice.objects.create(character=out[0], feature=sub_slot, slot=0, subclass=sub)
    ProficiencyMark.objects.create(character=out[1], kind="skill", key="perception")
    NumberAdjustment.objects.create(
        character=out[1], target="initiative", key="", amount=2, note="n"
    )
    CharacterAddedClass.objects.create(
        character=out[1], character_class=wizard, levels=1, position=1
    )
    return out


def _view(state):
    return {
        "levels": [(cl.character_class.pk, cl.level, cl.is_first) for cl in state.levels],
        "total": state.total,
        "features": [f.pk for f in state.features],
        "slots": [
            (s.feature.pk, s.slot, s.pick.pk if s.pick else None, s.pickable) for s in state.slots
        ],
        "picks": {k: p.pk for k, p in state.picks.items()},
        "marks": [m.pk for m in state.marks],
        "subclasses": {k: [s.pk for s in v] for k, v in state.subclasses.items()},
        "feats": [f.pk for f in state.feats],
        "chosen": {k: s.pk for k, s in state.chosen_subclasses.items()},
        "adjustments": {k: a.pk for k, a in state.adjustments.items()},
        "parts_slots": {k: p.pk for k, p in state.parts_slots.items()},
    }


def _fresh(characters):
    return list(Character.objects.filter(pk__in=[c.pk for c in characters]).order_by("pk"))


def test_preload_matches_load_build(memo):
    chars = _characters(_club("one")) + _characters(_club("two", "2014"))
    chars.append(Character.objects.create(club=chars[0].club, owner=chars[0].owner, name="Empty"))
    expected = {c.pk: _view(build._load_build(c)) for c in _fresh(chars)}
    fresh = _fresh(chars)
    build.preload_builds(fresh)
    for c in fresh:
        with CaptureQueriesContext(connection) as ctx:
            got = build.load_build(c)
        assert len(ctx) == 0
        assert _view(got) == expected[c.pk]


def test_preload_does_nothing_outside_a_memo():
    chars = _fresh(_characters(_club("one")))
    with CaptureQueriesContext(connection) as ctx:
        build.preload_builds(chars)
    assert len(ctx) == 0


def test_preload_query_count_is_flat(memo):
    club = _club("one")
    chars = _characters(club)
    owner = chars[0].owner
    fighter = CharacterClass.objects.get(club=club, name="Fighter")

    def count(batch):
        with CaptureQueriesContext(connection) as ctx:
            build.preload_builds(batch)
        return len(ctx)

    small = count(_fresh(chars))
    request_memo.clear()
    for i in range(12):
        Character.objects.create(
            club=club,
            owner=owner,
            name=f"X{i}",
            level=2,
            class_option=fighter,
            char_class="Fighter",
        )
    all_chars = list(Character.objects.filter(club=club))
    assert count(all_chars) == small

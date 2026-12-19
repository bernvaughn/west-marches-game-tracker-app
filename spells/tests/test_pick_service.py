"""Tests of the spell pick service: choose, remove, preview and the counts."""

from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from accounts.models import Membership
from character_build import adjustments
from spells import pick_service, picks
from spells.models import CharacterSpell, CharacterSpellChange, Spell
from spells.tests import factories

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner(club, player):
    return Membership.objects.get(user=player, club=club)


@pytest.fixture
def gm(club, game_master):
    return Membership.objects.get(user=game_master, club=club)


@pytest.fixture
def wizard(club, owner):
    cls = factories.wizard_class(club)
    character = factories.caster(club, owner, [(cls, 3)], intelligence=16)
    return character, f"class-{cls.pk}", cls


def _spell(club, name, level, cls=None, **kw):
    spell = Spell.objects.create(club=club, name=name, level=level, edition="2024", **kw)
    if cls is not None:
        spell.classes.add(cls)
    return spell


@pytest.fixture
def catalog(club, wizard):
    _character, _key, cls = wizard
    cantrips = [_spell(club, f"Cantrip {n}", 0, cls) for n in range(4)]
    spells = [_spell(club, f"Spell {n}", 1 + n % 2, cls) for n in range(7)]
    too_high = _spell(club, "Too High", 4, cls)
    return cantrips, spells, too_high


@pytest.mark.story("U755")
def test_choose_up_to_the_count_and_log_each(club, wizard, catalog, owner):
    character, key, _cls = wizard
    cantrips, spells, _ = catalog
    new = [(key, "cantrip", c.pk) for c in cantrips[:3]] + [
        (key, "spell", s.pk) for s in spells[:6]
    ]
    rows = pick_service.choose(character, new, by=owner)
    assert len(rows) == 9
    assert CharacterSpellChange.objects.filter(action="added").count() == 9
    with pytest.raises(ValidationError):
        pick_service.choose(character, [(key, "spell", spells[6].pk)], by=owner)
    with pytest.raises(ValidationError):
        pick_service.choose(character, [(key, "cantrip", cantrips[3].pk)], by=owner)


@pytest.mark.story("U755")
def test_a_spell_above_the_source_level_or_of_another_class_is_refused(
    club, wizard, catalog, owner
):
    character, key, _cls = wizard
    _, _, too_high = catalog
    cleric_only = _spell(club, "Cleric Only", 1, factories.paladin_class(club))
    for spell in (too_high, cleric_only):
        with pytest.raises(ValidationError):
            pick_service.choose(character, [(key, "spell", spell.pk)], by=owner)
    with pytest.raises(ValidationError):
        pick_service.choose(character, [("class-0", "spell", 1)], by=owner)
    assert not CharacterSpell.objects.exists()


@pytest.mark.story("U755")
def test_a_repeat_is_refused(wizard, catalog, owner):
    character, key, _cls = wizard
    _, spells, _ = catalog
    pick = (key, "spell", spells[0].pk)
    with pytest.raises(ValidationError):
        pick_service.choose(character, [pick, pick], by=owner)
    pick_service.choose(character, [pick], by=owner)
    with pytest.raises(ValidationError):
        pick_service.choose(character, [pick], by=owner)


@pytest.mark.story("U755")
def test_an_adjustment_line_raises_the_limit(wizard, catalog, owner):
    character, key, _cls = wizard
    cantrips, _, _ = catalog
    adjustments.set_adjustment(character, "cantrips_known", key, 1, "Feat", by=owner)
    assert pick_service.limits(character)[(key, "cantrip")] == 4
    new = [(key, "cantrip", c.pk) for c in cantrips]
    assert len(pick_service.choose(character, new, by=owner)) == 4


@pytest.mark.story("U755")
def test_preview_saves_nothing(wizard, catalog):
    character, key, _cls = wizard
    cantrips, _, _ = catalog
    blocks = pick_service.preview(character, [(key, "cantrip", cantrips[0].pk)])
    entry = blocks[0]["lists"][0]
    assert (entry["before"], entry["after"], entry["limit"]) == (0, 1, 3)
    assert not CharacterSpell.objects.exists()


@pytest.mark.story("U755")
def test_preview_says_how_many_to_untick_and_choose_still_refuses(wizard, catalog, owner):
    character, key, _cls = wizard
    cantrips, _, _ = catalog
    four = [(key, "cantrip", c.pk) for c in cantrips]
    over = pick_service.preview(character, four)[0]["lists"][0]["over"]
    assert over == "Wizard can have 3 cantrips. You ticked 4. Untick 1."
    within = pick_service.preview(character, four[:3])[0]["lists"][0]["over"]
    assert within == ""
    with pytest.raises(ValidationError, match="Wizard can have 3 cantrips. Choose fewer."):
        pick_service.choose(character, four, by=owner)


@pytest.mark.story("U756")
def test_the_owner_undoes_for_24_hours_with_a_fixed_clock(wizard, catalog, owner):
    character, key, _cls = wizard
    _, spells, _ = catalog
    (pick,) = pick_service.choose(character, [(key, "spell", spells[0].pk)], by=owner)
    pick = CharacterSpell.objects.select_related("character").get(pk=pick.pk)
    edge = pick.at + timedelta(hours=24)
    with pytest.raises(ValidationError):
        pick_service.remove(pick, by=owner, now=edge)
    pick_service.remove(pick, by=owner, now=edge - timedelta(minutes=1))
    assert not CharacterSpell.objects.exists()
    assert CharacterSpellChange.objects.filter(action="removed").count() == 1


@pytest.mark.story("U756")
def test_staff_remove_after_24_hours_with_a_note(wizard, catalog, owner, gm):
    character, key, _cls = wizard
    _, spells, _ = catalog
    (pick,) = pick_service.choose(character, [(key, "spell", spells[0].pk)], by=owner)
    late = timezone.now() + timedelta(days=3)
    assert not picks.can_remove(owner, pick, now=late)
    with pytest.raises(ValidationError):
        pick_service.remove(pick, by=gm, note="  ", now=late)
    pick_service.remove(pick, by=gm, note="Wrong list", now=late)
    change = CharacterSpellChange.objects.get(action="removed")
    assert change.note == "Wrong list" and change.by == gm
    with pytest.raises(ValidationError):
        pick_service.remove(pick, by=gm, note="Again", now=late)


@pytest.mark.story("U757")
def test_missing_names_the_source_until_the_picks_match(wizard, catalog, owner):
    character, key, _cls = wizard
    cantrips, spells, _ = catalog
    from character_build.build import load_build

    build = load_build(character)
    counts = picks.counts_for([character])
    assert pick_service.missing(character, counts, build=build) == ["Wizard"]
    new = [(key, "cantrip", c.pk) for c in cantrips[:3]] + [
        (key, "spell", s.pk) for s in spells[:6]
    ]
    pick_service.choose(character, new, by=owner)
    counts = picks.counts_for([character])
    assert pick_service.missing(character, counts, build=build) == []

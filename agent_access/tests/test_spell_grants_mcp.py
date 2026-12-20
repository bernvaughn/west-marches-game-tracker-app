"""Spell grant and spell list proposals through the MCP endpoint."""

import pytest

from accounts.models import Club, Membership, User
from agent_access.change_kinds import ChangeInvalid, get
from agent_access.models import ProposedChange
from agent_access.services import changes
from agent_access.tokens import create_token
from character_build.models import CharacterChoice
from character_options.effects import normalize
from character_options.models import CharacterClass, FeatureOption, OptionFeature, Subclass
from spells.models import FeatureSpell, Spell
from spells.tests.factories import caster

pytestmark = [pytest.mark.django_db, pytest.mark.story("A108")]


@pytest.fixture
def admin(club):
    user = User.objects.create_user("spell-admin@example.com", password="pw", display_name="Admin")
    Membership.objects.create(user=user, club=club, is_club_admin=True, is_game_master=True)
    return create_token(user, club, "Spell admin")


@pytest.fixture
def catalog(club):
    fighter = CharacterClass.objects.create(club=club, name="Fighter")
    wizard = CharacterClass.objects.create(club=club, name="Wizard")
    knight = Subclass.objects.create(club=club, character_class=fighter, name="Knight")
    bless = Spell.objects.create(club=club, name="Bless", level=1)
    shield = Spell.objects.create(club=club, name="Shield", level=1)
    return fighter, wizard, knight, bless, shield


def _call(call, admin, tool, **args):
    error, result = call(admin[1], tool, **args)
    assert not error, result
    return result["structuredContent"]


def _approve(data, admin):
    change = ProposedChange.objects.get(pk=data["proposed_change_id"])
    return changes.approve(change, admin[0].user)


def test_feature_spell_lifecycle(call, admin, catalog):
    _, _, knight, bless, shield = catalog
    data = _call(
        call,
        admin,
        "propose_option_feature",
        source_type="subclasses",
        source_id=knight.pk,
        name="Domain Spells",
        level=3,
        choice_kind="option",
        choice_count=1,
        options=[{"name": "Option"}],
        spells=[{"spell_id": bless.pk}],
    )
    original = [{"spell_id": bless.pk, "level": 3, "always_prepared": True}]
    assert data["payload"]["spells"] == [{**original[0], "option": None}]
    feature_id = _approve(data, admin).applied["feature_id"]
    rows = FeatureSpell.objects.filter(feature_id=feature_id)
    assert list(rows.values("spell_id", "level", "always_prepared")) == original

    feature = OptionFeature.objects.get(pk=feature_id)
    option = feature.options.get(name="Option")
    FeatureSpell.objects.create(feature=feature, option=option, spell=bless, level=3)
    rows = rows.filter(option__isnull=True)

    update = _call(
        call,
        admin,
        "propose_option_feature_update",
        feature_id=feature_id,
        spells=[{"spell_id": shield.pk, "level": 5, "always_prepared": False}],
    )
    change = _approve(update, admin)
    diff = [row for row in get(change.kind).diff(change) if row.label == "Spells"]
    assert len(diff) == 1
    assert diff[0].before == (
        "Bless (from 3, always prepared), Bless (Option) (from 3, always prepared)"
    )
    assert diff[0].after == "Shield (from 5, on the list)"
    assert list(rows.values("spell_id", "level", "always_prepared")) == [
        {"spell_id": shield.pk, "level": 5, "always_prepared": False},
    ]
    assert not FeatureSpell.objects.filter(option__isnull=False).exists()
    changes.undo(change, admin[0].user)
    assert FeatureSpell.objects.filter(option=option, spell=bless).exists()
    assert list(rows.values("spell_id", "level", "always_prepared")) == original

    _approve(
        _call(
            call,
            admin,
            "propose_option_feature_update",
            feature_id=feature_id,
            description="Grants spells.",
        ),
        admin,
    )
    assert list(rows.values("spell_id", "level", "always_prepared")) == original


def test_grant_edits_invalidate_pending_proposals(call, admin, catalog):
    _, _, knight, bless, shield = catalog
    feature = OptionFeature.objects.create(
        club=knight.club,
        subclass=knight,
        name="Spells",
        level=3,
    )
    FeatureSpell.objects.create(feature=feature, spell=bless, level=3)
    error, result = call(
        admin[1],
        "propose_option_feature_update",
        feature_id=feature.pk,
        level=4,
    )
    assert error
    assert "replacement list" in result["content"][0]["text"]

    stale = _call(
        call,
        admin,
        "propose_option_feature_update",
        feature_id=feature.pk,
        spells=[{"spell_id": shield.pk}],
    )
    clear = _call(call, admin, "propose_option_feature_update", feature_id=feature.pk, spells=[])
    _approve(clear, admin)
    with pytest.raises(ChangeInvalid, match="changed since it was proposed"):
        _approve(stale, admin)
    assert not feature.spell_grants.exists()


def test_bad_grant_reports_all_errors(call, admin, catalog):
    fighter, _, _, bless, _ = catalog
    bless.edition = "2014"
    bless.save(update_fields=["edition"])
    other_club = Club.objects.create(name="Other", slug="other")
    foreign = Spell.objects.create(club=other_club, name="Cure Wounds", level=1)
    error, result = call(
        admin[1],
        "propose_option_feature",
        source_type="classes",
        source_id=fighter.pk,
        name="Bad Grants",
        level=3,
        edition="2024",
        spells=[{"spell_id": foreign.pk, "level": 1}, {"spell_id": bless.pk}],
    )
    assert error
    message = result["content"][0]["text"]
    assert "Only a subclass or species feature" in message
    assert "in this club" in message
    assert "before the feature's level" in message
    assert "covers the feature's edition" in message
    assert not ProposedChange.objects.exists()


def test_subclass_create_and_clear_spell_list(call, admin, catalog):
    fighter, wizard, _, bless, _ = catalog
    data = _call(
        call,
        admin,
        "propose_subclass",
        class_id=fighter.pk,
        name="Spell Knight",
        spell_list_class_id=wizard.pk,
        features=[{"name": "Spellcasting", "level": 3, "spells": [{"spell_id": bless.pk}]}],
    )
    sub = _approve(data, admin).target
    assert sub.spell_list_class_id == wizard.pk
    assert sub.features.get().spell_grants.get().spell == bless

    update = _call(
        call, admin, "propose_subclass_update", subclass_id=sub.pk, spell_list_class_id=0
    )
    change = _approve(update, admin)
    sub.refresh_from_db()
    assert sub.spell_list_class_id is None
    changes.undo(change, admin[0].user)
    sub.refresh_from_db()
    assert sub.spell_list_class_id == wizard.pk


def test_grants_and_spell_list_reads(call, describe_via_mcp, admin, catalog):
    fighter, wizard, knight, bless, shield = catalog
    club = fighter.club
    knight.spell_list_class = wizard
    knight.save(update_fields=["spell_list_class"])
    slot = OptionFeature.objects.create(
        club=club,
        character_class=fighter,
        name="Subclass",
        level=3,
        choice_kind="subclass",
    )
    feature = OptionFeature.objects.create(
        club=club,
        subclass=knight,
        name="Spellcasting",
        level=3,
        choice_kind="option",
        choice_count=1,
        effects=normalize(
            [{"target": "spellcasting", "key": "intelligence", "amount": "third_caster"}]
        ),
    )
    FeatureSpell.objects.create(feature=feature, spell=bless, level=3)
    FeatureSpell.objects.create(feature=feature, spell=shield, level=5, always_prepared=False)
    owner = Membership.objects.get(user=admin[0].user, club=club)
    hero = caster(club, owner, [(fighter, 3)], intelligence=16)
    CharacterChoice.objects.create(character=hero, feature=slot, slot=0, subclass=knight)

    subclass = _call(call, admin, "list_subclasses", class_id=fighter.pk)["subclasses"][0]
    assert (subclass["spell_list_class_id"], subclass["spell_list_class_name"]) == (
        wizard.pk,
        "Wizard",
    )

    option = FeatureOption.objects.create(feature=feature, name="Option")
    FeatureSpell.objects.create(feature=feature, option=option, spell=shield, level=3)
    data = _call(call, admin, "list_option_features", source_type="subclasses", source_id=knight.pk)
    prepared = {"spell_id": bless.pk, "name": "Bless", "spell_level": 1, "always_prepared": True}
    shield_row = {
        "spell_id": shield.pk,
        "name": "Shield",
        "spell_level": 1,
        "always_prepared": True,
    }
    assert data["features"][0]["spells"] == [
        {**prepared, "level": 3, "option": None},
        {**shield_row, "level": 3, "option": "Option"},
        {**shield_row, "level": 5, "always_prepared": False, "option": None},
    ]
    data = _call(call, admin, "get_character", character_id=hero.pk)
    (source,) = data["build"]["spellcasting"]["sources"]
    assert source["key"] == f"class-{fighter.pk}"
    assert source["list_class_id"] == wizard.pk
    assert source["granted"] == [{**prepared, "from": knight.name}]

    for topic, key in [("character_build", "character_build_rule"), ("spells", "spells_rule")]:
        error, description = describe_via_mcp(admin[1], topic=topic)
        assert not error
        assert "Always prepared" in description[key]
        assert "class's list" in description[key] or "class's spell list" in description[key]

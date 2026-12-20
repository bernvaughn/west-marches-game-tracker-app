"""Subclass spell grants and their effect on Choose Spells."""

import pytest
from django.core.exceptions import ValidationError
from django.db.models import ProtectedError
from django.urls import reverse

from accounts.models import Membership
from agent_access.change_kinds import ChangeNotUndoable
from agent_access.services import changes
from agent_access.tokens import create_token
from character_build.build import load_build
from character_build.models import CharacterChoice
from character_options.models import FeatureOption, OptionFeature, Subclass
from spells import grants
from spells.models import CharacterSpell, FeatureSpell, Spell
from spells.tests import factories

pytestmark = pytest.mark.django_db


@pytest.fixture
def subclass_caster(club, player):
    owner = Membership.objects.get(user=player, club=club)
    wizard = factories.wizard_class(club)
    paladin = factories.paladin_class(club)
    slot = OptionFeature.objects.create(
        club=club, character_class=wizard, name="Tradition", choice_kind="subclass", edition="2024"
    )
    subclass = Subclass.objects.create(
        club=club, character_class=wizard, name="Tradition of Light", edition="2024"
    )
    feature = OptionFeature.objects.create(
        club=club, subclass=subclass, name="Tradition Spells", edition="2024"
    )
    hero = factories.caster(club, owner, [(wizard, 1), (paladin, 3)])
    CharacterChoice.objects.create(character=hero, feature=slot, slot=0, subclass=subclass)
    return hero, wizard, paladin, feature


@pytest.mark.story("U777")
@pytest.mark.story("U778")
def test_choose_spells_with_subclass_grants(club, player, login, subclass_caster):
    hero, wizard, paladin, feature = subclass_caster
    expanded = Spell.objects.create(club=club, name="Expanded Light", level=1)
    expanded.classes.add(paladin)
    prepared = Spell.objects.create(club=club, name="Prepared Light", level=1)
    prepared.classes.add(wizard)
    regular = [
        Spell.objects.create(club=club, name=f"Regular Spell {i}", level=1) for i in range(4)
    ]
    FeatureSpell.objects.create(feature=feature, spell=expanded, level=1, always_prepared=False)
    FeatureSpell.objects.create(feature=feature, spell=prepared, level=1)

    client = login(player)
    url = reverse("spells:choose", args=[club.slug, hero.pk])
    source_key = f"class-{wizard.pk}"
    page = client.get(url)
    assert page.status_code == 200
    wizard_block = next(
        block for block in page.context["blocks"] if block["source"].key == source_key
    )
    choices = {row["spell"].pk for row in wizard_block["lists"][1]["offered"]}
    assert expanded.pk in choices
    assert prepared.pk not in choices

    field = f"pick-{source_key}-spell"
    response = client.post(
        url, {field: [expanded.pk, *(spell.pk for spell in regular[:3])], "action": "confirm"}
    )
    assert response.status_code == 302
    assert set(
        CharacterSpell.objects.filter(character=hero, source_key=source_key).values_list(
            "spell_id", flat=True
        )
    ) == {expanded.pk, *(spell.pk for spell in regular[:3])}

    response = client.post(url, {field: [regular[3].pk], "action": "confirm"})
    assert response.status_code == 400
    assert b"can have 4 spells" in response.content


@pytest.mark.story("U777")
def test_grant_validation(club, other_club, subclass_caster):
    _hero, wizard, _paladin, feature = subclass_caster
    spell = Spell.objects.create(club=club, name="Light", level=1)
    other_spell = Spell.objects.create(club=other_club, name="Light", level=1)
    feature.level = 2
    FeatureSpell(feature=feature, spell=spell, level=2).clean()

    for grant, field in [
        (FeatureSpell(feature=feature, spell=other_spell, level=2), "spell"),
        (FeatureSpell(feature=feature, spell=spell, level=1), "level"),
        (FeatureSpell(feature=wizard.features.first(), spell=spell, level=2), "feature"),
    ]:
        with pytest.raises(ValidationError) as error:
            grant.clean()
        assert set(error.value.message_dict) == {field}

    spell.edition = "2024"
    FeatureSpell(feature=feature, spell=spell, level=2).clean()
    for edition in ("2014", ""):
        feature.edition = edition
        with pytest.raises(ValidationError, match="covers the feature's edition"):
            FeatureSpell(feature=feature, spell=spell, level=2).clean()


@pytest.mark.story("U777")
def test_reader_filters_and_deduplicates_in_one_query(
    club, subclass_caster, django_assert_num_queries
):
    hero, wizard, _paladin, feature = subclass_caster
    opt = Subclass.objects.create(club=club, character_class=wizard, name="Other Tradition")
    other = OptionFeature.objects.create(club=club, subclass=opt, name="Other Spells")
    extra = OptionFeature.objects.create(club=club, subclass=feature.subclass, name="Extra Spells")
    inactive = OptionFeature.objects.create(
        club=club, subclass=feature.subclass, name="Retired Spells", is_active=False
    )
    spell = Spell.objects.create(club=club, name="Light", level=1)
    FeatureSpell.objects.create(feature=feature, spell=spell, level=1, always_prepared=False)
    FeatureSpell.objects.create(feature=extra, spell=spell, level=1)
    for origin, name, level, attrs in [
        (feature, "Later", 2, {}),
        (other, "Other Subclass", 1, {}),
        (inactive, "Inactive Feature", 1, {}),
        (feature, "Inactive Spell", 1, {"is_active": False}),
        (feature, "Old Edition", 1, {"edition": "2014"}),
    ]:
        blocked_spell = Spell.objects.create(club=club, name=name, level=1, **attrs)
        FeatureSpell.objects.create(feature=origin, spell=blocked_spell, level=level)

    option = FeatureOption.objects.create(feature=feature, name="Option")
    option_spell = Spell.objects.create(club=club, name="Option Spell", level=1)
    FeatureSpell.objects.create(feature=feature, option=option, spell=option_spell, level=1)

    build = load_build(hero)
    with django_assert_num_queries(1):
        found = grants.for_character(hero, build=build)
        assert [
            (g.source_key, g.spell, g.feature, g.from_name, g.always_prepared) for g in found
        ] == [(f"class-{wizard.pk}", spell, extra, feature.subclass.name, True)]

    hero.level += 1
    assert {g.spell.name for g in grants.for_character(hero)} == {"Light", "Later"}

    CharacterChoice.objects.filter(character=hero).delete()
    build = load_build(hero)
    with django_assert_num_queries(0):
        assert grants.for_character(hero, build=build) == ()


@pytest.mark.story("U777")
def test_catalog_protects_granted_spell(club, subclass_caster, club_admin_client):
    _hero, _wizard, _paladin, feature = subclass_caster
    spell = Spell.objects.create(club=club, name="Protected Light", level=1)
    FeatureSpell.objects.create(feature=feature, spell=spell, level=1)

    url = reverse("spell_admin:delete", args=[club.slug, spell.pk])
    page = club_admin_client.get(url)
    assert page.status_code == 200
    assert b"A feature grants this spell. Turn it off instead." in page.content
    assert club_admin_client.post(url).status_code == 302
    with pytest.raises(ProtectedError):
        spell.delete()
    assert Spell.objects.filter(pk=spell.pk).exists()


@pytest.mark.story("U777")
def test_undo_creation_refuses_granted_spell(club, club_admin, subclass_caster):
    _hero, _wizard, _paladin, feature = subclass_caster
    connection, _secret = create_token(club_admin, club, "Admin agent")
    change, _ = changes.propose(connection, "spell_create", {"name": "Protected Light", "level": 1})
    change = changes.approve(change, club_admin)
    spell_id = change.applied["spell_id"]
    FeatureSpell.objects.create(feature=feature, spell_id=spell_id, level=1)

    with pytest.raises(ChangeNotUndoable, match="A feature grants this spell"):
        changes.undo(change, club_admin)
    assert Spell.objects.filter(pk=spell_id).exists()


@pytest.mark.story("U780")
def test_granted_spells_show_on_sheet_choose_page_and_play_copy(
    club, player, login, subclass_caster
):
    from django.test import RequestFactory

    from play_tracker.tracker import tracker_for
    from spells import panel_spells

    hero, wizard, _paladin, feature = subclass_caster
    expanded = Spell.objects.create(club=club, name="Expanded Light", level=1)
    expanded.classes.add(wizard)
    always = Spell.objects.create(club=club, name="Prepared Light", level=1)
    FeatureSpell.objects.create(feature=feature, spell=expanded, level=1, always_prepared=False)
    FeatureSpell.objects.create(feature=feature, spell=always, level=1)

    request = RequestFactory().get("/")
    request.user = player
    ctx = panel_spells.context(request, hero)
    block = next(b for b in ctx["blocks"] if b["label"] == wizard.name)
    assert [(g["spell"].name, g["from"]) for g in block["granted"]] == [
        ("Prepared Light", "Tradition of Light")
    ]
    assert block["rows"][1]["text"].startswith("Prepared 0 of")

    client = login(player)
    page = client.get(reverse("spells:choose", args=[club.slug, hero.pk]))
    html = page.content.decode()
    assert "Always prepared: 1" in html
    assert "from Tradition of Light" in html
    assert "Expanded Light" in html

    rows = {r.name: r for r in tracker_for(hero).spells}
    assert rows["Prepared Light"].always is True


@pytest.mark.story("U780")
def test_choose_page_says_which_list_a_subclass_uses(club, player, login, subclass_caster):
    hero, wizard, paladin, _feature = subclass_caster
    subclass = Subclass.objects.get(name="Tradition of Light")
    subclass.spell_list_class = paladin
    subclass.save()
    page = login(player).get(reverse("spells:choose", args=[club.slug, hero.pk]))
    assert "Uses the Paladin spell list" in page.content.decode()

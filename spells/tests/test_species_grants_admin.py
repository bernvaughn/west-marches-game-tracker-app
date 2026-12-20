"""Spell grants in the species feature editor."""

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.urls import reverse

from character_options.models import (
    Background,
    CharacterClass,
    FeatureOption,
    OptionFeature,
    Species,
)
from spells.models import FeatureSpell, Spell

pytestmark = [pytest.mark.django_db, pytest.mark.story("U819")]


@pytest.fixture
def feature(club):
    species = Species.objects.create(club=club, name="Dragonborn")
    return OptionFeature.objects.create(
        club=club, species=species, name="Draconic Ancestry", choice_kind="option", level=3
    )


def test_species_grants_on_feature_edit_page(club, club_admin, login, feature):
    option = FeatureOption.objects.create(feature=feature, name="Brass")
    FeatureOption.objects.create(feature=feature, name="Archived", is_active=False)
    spell = Spell.objects.create(club=club, name="Fire Bolt", level=0)
    edit = reverse(
        "character_options:feature_edit",
        args=[club.slug, "species", feature.species_id, feature.pk],
    )
    add = reverse("spell_admin:grant_add", args=[club.slug, feature.pk])
    client = login(club_admin)

    page = client.get(edit)
    assert page.status_code == 200
    assert b"Granted spells" in page.content
    form = page.context["grant_form"]
    assert list(form.fields["option"].queryset) == [option]
    assert b"The feature itself" in page.content
    assert b"Character level" in page.content
    assert b"id_grant_always_prepared" not in page.content

    data = {"spell": spell.pk, "level": 3, "always_prepared": ""}
    destination = edit + "#feature-spells-section"
    response = client.post(add, data, follow=True)
    assert response.redirect_chain == [(destination, 302)]
    assert b"Fire Bolt granted from character level 3." in response.content

    response = client.post(add, {**data, "option": option.pk}, follow=True)
    assert response.redirect_chain == [(destination, 302)]
    assert b"From character level 3" in response.content
    assert b"Option: Brass" in response.content
    whole_feature_grant = feature.spell_grants.get(option=None)
    option_grant = feature.spell_grants.get(option=option)
    assert whole_feature_grant.always_prepared
    assert option_grant.always_prepared

    for grant in (option_grant, whole_feature_grant):
        remove = reverse("spell_admin:grant_remove", args=[club.slug, feature.pk, grant.pk])
        assert client.post(remove).url == destination
    assert not feature.spell_grants.exists()


@pytest.mark.parametrize("duplicate", [False, True])
def test_species_grant_errors_render_on_feature_editor(club, club_admin, login, feature, duplicate):
    other_feature = OptionFeature.objects.create(club=club, species=feature.species, name="Other")
    owner = feature if duplicate else other_feature
    option = FeatureOption.objects.create(feature=owner, name="Gold")
    spell = Spell.objects.create(club=club, name="Light", level=0)
    if duplicate:
        FeatureSpell.objects.create(feature=feature, option=option, spell=spell, level=3)
    add = reverse("spell_admin:grant_add", args=[club.slug, feature.pk])
    edit = reverse(
        "character_options:feature_edit",
        args=[club.slug, "species", feature.species_id, feature.pk],
    )

    response = login(club_admin).post(add, {"option": option.pk, "spell": spell.pk, "level": 3})

    assert response.status_code == 400
    assert f'action="{edit}"'.encode() in response.content
    assert b"Granted spells" in response.content
    field = "spell" if duplicate else "option"
    assert list(response.context["grant_form"].errors) == [field]
    assert feature.spell_grants.count() == int(duplicate)


@pytest.mark.parametrize(
    ("case", "field", "message"),
    [
        ("class", "feature", "Choose a subclass or species feature."),
        ("background", "feature", "Choose a subclass or species feature."),
        ("other option", "option", "Choose an option of this feature."),
        ("unprepared", "always_prepared", "A species grant is always prepared."),
    ],
)
def test_species_grant_validation(club, feature, case, field, message):
    spell = Spell.objects.create(club=club, name="Light", level=0)
    grant = FeatureSpell(feature=feature, spell=spell, level=3)
    if case == "class":
        source = CharacterClass.objects.create(club=club, name="Wizard")
        grant.feature = OptionFeature.objects.create(club=club, character_class=source, name="Gift")
    elif case == "background":
        source = Background.objects.create(club=club, name="Sage")
        grant.feature = OptionFeature.objects.create(club=club, background=source, name="Gift")
    elif case == "other option":
        other = OptionFeature.objects.create(club=club, species=feature.species, name="Other")
        grant.option = FeatureOption.objects.create(feature=other, name="Gold")
    else:
        grant.always_prepared = False

    with pytest.raises(ValidationError) as error:
        grant.clean()
    assert error.value.message_dict == {field: [message]}


def test_grant_uniqueness_is_per_feature_or_option(club, feature):
    spell = Spell.objects.create(club=club, name="Light", level=0)
    brass = FeatureOption.objects.create(feature=feature, name="Brass")
    gold = FeatureOption.objects.create(feature=feature, name="Gold")
    for option in (None, brass, gold):
        FeatureSpell.objects.create(feature=feature, option=option, spell=spell, level=3)
        with pytest.raises(IntegrityError), transaction.atomic():
            FeatureSpell.objects.create(feature=feature, option=option, spell=spell, level=4)
    assert feature.spell_grants.count() == 3

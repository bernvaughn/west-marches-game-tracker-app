"""Backgrounds with no rules data are labelled, and the pick says what the player gets."""

import pytest
from django.urls import reverse

from character_options.background_notes import (
    NO_RULES_LABEL,
    NO_RULES_LINE,
    PLAIN_LINE,
    no_rules_notes,
)
from character_options.models import Background, OptionFeature
from character_options.services import seed_default_options
from character_options.srd_seed import seed_srd_features
from items.models import Item
from starting_equipment.models import (
    StartingEquipmentBackgroundEntry,
    StartingEquipmentBackgroundLine,
    StartingEquipmentTemplate,
)

pytestmark = [pytest.mark.django_db, pytest.mark.story("U2464")]

SRD = {"Acolyte", "Criminal", "Sage", "Soldier"}


@pytest.fixture
def seeded(club):
    seed_default_options(club)
    seed_srd_features(club, editions=("2024",))
    return club


def _kit(club, name, coins_cp):
    template = StartingEquipmentTemplate.objects.filter(club=club, is_active=True).first()
    template = template or StartingEquipmentTemplate.objects.create(club=club, name="Kit")
    return StartingEquipmentBackgroundEntry.objects.create(
        template=template,
        background_option=Background.objects.get(club=club, name=name),
        coins_cp=coins_cp,
    )


def test_twelve_are_listed_and_the_srd_four_are_not(seeded):
    notes = no_rules_notes(seeded)
    assert len(notes) == 12
    assert not SRD & set(notes)
    assert all(
        line.startswith(NO_RULES_LINE) for line in no_rules_notes(seeded, club_admin=True).values()
    )
    assert all(line.startswith(PLAIN_LINE) for line in notes.values())
    assert "rules data" not in " ".join(notes.values())


def test_gm_added_active_feature_removes_the_note(seeded):
    background = Background.objects.get(club=seeded, name="Guard")
    feature = OptionFeature.objects.create(
        club=seeded, background=background, name="Watchful", description="x", edition="2024"
    )
    assert "Guard" not in no_rules_notes(seeded)
    feature.is_active = False
    feature.save()
    assert "Guard" in no_rules_notes(seeded)


def test_fifty_gp_follows_the_kit(seeded):
    assert "GP" not in no_rules_notes(seeded)["Guard"]
    _kit(seeded, "Guard", 5000)
    assert no_rules_notes(seeded)["Guard"] == PLAIN_LINE + " You get 50 GP."
    admin = no_rules_notes(seeded, club_admin=True)
    assert admin["Guard"] == NO_RULES_LINE + " You get 50 GP."
    entry = _kit(seeded, "Noble", 5000)
    StartingEquipmentBackgroundLine.objects.create(
        background_entry=entry, item=_item(seeded), quantity=1
    )
    assert "GP" not in no_rules_notes(seeded)["Noble"]


def _item(club):
    return Item.objects.create(club=club, name="Rope", value_cp=100)


def test_2014_club_with_no_background_kit_gets_no_gp_sentence(seeded):
    StartingEquipmentTemplate.objects.create(club=seeded, name="2014 kit")
    seeded.rules_edition = "2014"
    seeded.save()
    seed_srd_features(seeded, editions=("2014",))
    notes = no_rules_notes(seeded, edition="2014")
    assert notes
    assert all("GP" not in line for line in notes.values())


def test_query_count_is_flat(seeded, django_assert_max_num_queries):
    with django_assert_max_num_queries(4):
        no_rules_notes(seeded)


def test_full_form_labels_the_option_and_carries_the_line(seeded, club_admin, login):
    response = login(club_admin).get(reverse("characters:create", args=[seeded.slug]))
    html = response.content.decode()
    assert f"Guard {NO_RULES_LABEL}" in html
    assert f"Acolyte {NO_RULES_LABEL}" not in html
    assert NO_RULES_LINE in html
    assert 'data-option-summary="id_background"' in html

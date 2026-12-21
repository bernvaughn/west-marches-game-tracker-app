"""Weapon mastery picks through the player choices, sheet and play copy pages."""

from datetime import timedelta

import pytest
from bs4 import BeautifulSoup
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from accounts.club_seeding import seed_new_club
from character_build.choices import validate_pick
from character_build.models import CharacterChoice
from character_options.models import CharacterClass, OptionFeature
from items.models import Item
from play_tracker.models import PlayCopy
from play_tracker.tests import factories

pytestmark = pytest.mark.django_db


@pytest.fixture
def fighter(club, character):
    club.rules_edition = "2024"
    club.save(update_fields=["rules_edition"])
    seed_new_club(club)
    character.class_option = CharacterClass.objects.get(club=club, name="Fighter")
    character.level = 4
    character.rules_edition = "2024"
    character.save()
    return character


@pytest.mark.story("U854")
@pytest.mark.story("U855")
def test_seeded_fighter_picks_and_shows_four_masteries(club, fighter, login, player):
    client = login(player)
    args = [club.slug, fighter.pk]
    choices_url = reverse("character_build:choices", args=args)
    feature = OptionFeature.objects.get(
        character_class=fighter.class_option, edition="2024", choice_kind="mastery"
    )
    picks = [("Longsword", "Sap"), ("Dagger", "Nick"), ("Rapier", "Vex"), ("Longbow", "Slow")]
    items = {item.name: item for item in Item.objects.filter(club=club).exclude(mastery="")}
    ids = {name: item.pk for name, item in items.items()}

    def pick_field(slot):
        return f"pick-{feature.pk}-{slot}-value"

    assert client.post(choices_url, {pick_field(0): ids["Longsword"]}).status_code == 302
    duplicate = client.post(choices_url, {pick_field(1): ids["Longsword"]})
    assert duplicate.status_code == 400
    assert b"Longsword is already a weapon mastery pick." in duplicate.content

    rest = {pick_field(slot): ids[name] for slot, (name, _) in enumerate(picks[1:], start=1)}
    assert client.post(choices_url, rest).status_code == 302
    client.post(choices_url, {pick_field(4): ids["Spear"]})
    with pytest.raises(ValidationError, match="That slot does not exist"):
        validate_pick(fighter, feature, 4, items["Spear"])
    assert list(
        CharacterChoice.objects.filter(character=fighter, feature=feature)
        .order_by("slot")
        .values_list("slot", "weapon__name")
    ) == [(slot, name) for slot, (name, _) in enumerate(picks)]

    sheet = client.get(reverse("characters:detail", args=args))
    assert sheet.status_code == 200
    for name, mastery in picks:
        assert f"{name} ({mastery})" in sheet.content.decode()

    started = client.post(reverse("play_tracker:start", args=args))
    assert started.status_code == 302
    copy = PlayCopy.objects.get(character=fighter)
    assert copy.snapshot["reference"]["masteries"] == [
        {"weapon": name, "property": mastery} for name, mastery in picks
    ]
    response = client.get(started.url, {"tab": "features"})
    assert response.status_code == 200
    page = BeautifulSoup(response.content, "html.parser")
    box = page.select_one('#pc-tab-features-panel section[aria-labelledby="pc-masteries"]')
    assert box.h3.get_text(strip=True) == "Weapon mastery"
    assert [row.get_text(strip=True) for row in box.select("li")] == [
        f"{name}: {mastery}" for name, mastery in picks
    ]


@pytest.mark.story("U855")
@pytest.mark.parametrize("old_copy", [False, True])
def test_play_copy_without_masteries_renders(club, character, login, player, old_copy):
    copy = factories.make_play_copy(character)
    if old_copy:
        copy.snapshot["reference"].pop("masteries", None)
        copy.save(update_fields=["snapshot"])
    url = reverse("play_tracker:play_copy", args=[club.slug, copy.pk])
    response = login(player).get(url, {"tab": "features"})
    assert response.status_code == 200
    assert b'id="pc-masteries"' not in response.content


@pytest.mark.story("U854")
def test_owner_replaces_a_mastery_pick_after_25_hours(club, fighter, login, player):
    client = login(player)
    args = [club.slug, fighter.pk]
    choices_url = reverse("character_build:choices", args=args)
    feature = OptionFeature.objects.get(
        character_class=fighter.class_option, edition="2024", choice_kind="mastery"
    )
    longsword = Item.objects.get(club=club, name="Longsword")
    dagger = Item.objects.get(club=club, name="Dagger")
    pick_field = f"pick-{feature.pk}-0-value"
    assert client.post(choices_url, {pick_field: longsword.pk}).status_code == 302
    pick = CharacterChoice.objects.filter(character=fighter, feature=feature, slot=0)
    assert pick.get().weapon == longsword
    pick.update(chosen_at=timezone.now() - timedelta(hours=25))

    page = client.get(choices_url)
    assert page.status_code == 200
    clear_url = reverse("character_build:choice_clear", args=[*args, feature.pk, 0])
    cleared = client.post(clear_url, {"back": "choices"})
    assert cleared.status_code == 302
    assert cleared.url == choices_url
    assert BeautifulSoup(page.content, "html.parser").find("form", action=clear_url)
    assert not pick.exists()

    assert client.post(choices_url, {pick_field: dagger.pk}).status_code == 302
    assert pick.get().weapon == dagger
    assert b"Dagger (Nick)" in client.get(choices_url).content

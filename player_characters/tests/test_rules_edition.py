import pytest

from character_options.models import Species
from character_options.services import seed_default_options
from player_characters.character_forms import CharacterForm
from player_characters.models import Character


def _species_choices(club, instance=None):
    form = CharacterForm(club=club, instance=instance)
    return {value for value, _ in form.fields["species"].widget.choices}


@pytest.mark.story("U371")
@pytest.mark.django_db
def test_new_character_is_stamped_with_club_edition(club, player):
    from accounts.models import Membership

    owner = Membership.objects.get(user=player, club=club)
    assert Character.objects.create(club=club, owner=owner, name="A").rules_edition == "2024"
    club.rules_edition = "2014"
    club.save()
    assert Character.objects.create(club=club, owner=owner, name="B").rules_edition == "2014"
    club.rules_edition = "2024"
    club.save()
    kept = Character.objects.create(club=club, owner=owner, name="C", rules_edition="2014")
    assert kept.rules_edition == "2014"


@pytest.mark.story("U371")
@pytest.mark.django_db
def test_species_picker_follows_edition(club, character):
    seed_default_options(club)
    all_names = set(Species.objects.for_club(club).values_list("name", flat=True))
    assert {"Orc", "Aasimar", "Half-Elf", "Half-Orc", "Goliath"} <= all_names
    Species.objects.filter(club=club, name__in=["Orc", "Aasimar"]).update(edition="2024")

    assert all_names <= _species_choices(club)

    club.rules_edition = "2014"
    club.save()
    choices = _species_choices(club)
    assert not {"Orc", "Aasimar"} & choices
    assert {"Half-Elf", "Half-Orc", "Goliath"} <= choices

    character.species = "Orc"
    assert "Orc" in _species_choices(club, character)

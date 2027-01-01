import pytest
from django.contrib.messages import get_messages
from django.urls import reverse

from downtime.models import DowntimePointEntry
from player_characters.models import PERSONALITY_FIELDS, Character

OTHER = "Other"


@pytest.fixture
def url(character):
    return reverse("characters:edit", args=[character.club.slug, character.pk])


@pytest.fixture
def about_url(character):
    return reverse("characters:setup_about", args=[character.club.slug, character.pk])


def _post(login, player, url, **fields):
    return login(player).post(url, {"name": "Aria", **fields})


@pytest.mark.story("U248001")
@pytest.mark.parametrize("field", ["char_class", "species", "background", "pronouns"])
def test_other_without_text_is_refused(login, player, character, url, field):
    setattr(character, field, "Keep")
    character.save()
    response = _post(login, player, url, **{field: OTHER, f"{field}_freetext": "  "})
    assert response.status_code == 200
    assert f"{field}_freetext" in response.context["form"].errors
    character.refresh_from_db()
    assert getattr(character, field) == "Keep"


@pytest.mark.story("U248001")
def test_other_without_text_on_about_page(login, player, character, about_url):
    character.pronouns = "they/them"
    character.save()
    response = _post(login, player, about_url, pronouns=OTHER, pronouns_freetext="")
    assert response.status_code == 200
    assert "pronouns_freetext" in response.context["form"].errors
    character.refresh_from_db()
    assert character.pronouns == "they/them"


@pytest.mark.story("U248001")
def test_blank_option_clears_and_other_text_saves(login, player, character, url):
    character.species = "Elf"
    character.save()
    assert _post(login, player, url, species="").status_code == 302
    character.refresh_from_db()
    assert character.species == ""
    _post(login, player, url, species=OTHER, species_freetext="Warforged")
    character.refresh_from_db()
    assert character.species == "Warforged"


@pytest.mark.story("U248002")
@pytest.mark.parametrize("page", ["url", "about_url"])
def test_inches_without_feet_is_refused(login, player, character, request, page):
    target = request.getfixturevalue(page)
    response = _post(login, player, target, height_feet="", height_inches="7")
    assert response.status_code == 200
    assert "height_feet" in response.context["form"].errors
    character.refresh_from_db()
    assert character.height_in is None


@pytest.mark.story("U248002")
def test_zero_feet_is_accepted(login, player, character, url):
    assert _post(login, player, url, height_feet="0", height_inches="7").status_code == 302
    character.refresh_from_db()
    assert character.height_in == 7


@pytest.mark.story("U248003")
def test_level_above_20_is_refused_on_edit(login, player, character, url):
    response = _post(login, player, url, level="21")
    assert response.status_code == 200
    assert "Enter a level from 1 to 20." in response.context["form"].errors["level"]
    assert _post(login, player, url, level="20").status_code == 302
    character.refresh_from_db()
    assert character.level == 20


@pytest.mark.story("U248003")
def test_level_above_20_is_refused_on_create(login, player, club):
    url = reverse("characters:create", args=[club.slug])
    response = login(player).post(url, {"name": "New", "level": "21"})
    assert response.status_code == 200
    assert "level" in response.context["form"].errors
    assert not Character.objects.filter(name="New").exists()


@pytest.mark.story("U248003")
def test_saved_level_above_20_still_opens_and_keeps_level(login, player, character, url):
    Character.objects.filter(pk=character.pk).update(level=25)
    assert login(player).get(url).status_code == 200
    response = _post(login, player, url, name="Aria B", level="25")
    assert response.status_code == 302
    character.refresh_from_db()
    assert (character.name, character.level) == ("Aria B", 25)


@pytest.mark.story("U248004")
def test_one_message_names_both_points(login, player, character, url):
    fields = {
        "height_feet": "5",
        "weight_lb": "150",
        "physical_description": "x" * 20,
        **dict.fromkeys(PERSONALITY_FIELDS, "private123"),
    }
    response = _post(login, player, url, **fields)
    messages = [str(m) for m in get_messages(response.wsgi_request)]
    assert messages == ["Saved Aria. +2 downtime points: appearance and personality."]
    notes = set(
        DowntimePointEntry.objects.filter(character=character).values_list("note", flat=True)
    )
    assert notes == {"Described Aria", "Filled in the personality of Aria"}

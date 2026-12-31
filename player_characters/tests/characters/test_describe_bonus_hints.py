import pytest
from django.urls import reverse

from play_sessions.models import SessionSettings
from player_characters import setup
from player_characters.models import PERSONALITY_FIELDS

pytestmark = pytest.mark.story("U2424")


@pytest.mark.parametrize("page", ["edit", "setup_about"])
def test_bonus_hints(login, player, game_master, character, club, page):
    url = reverse(f"characters:{page}", args=[club.slug, character.pk])
    settings = SessionSettings.objects.create(club=club, appearance_bonus_points=3)
    client = login(player)
    html = client.get(url).content.decode()
    assert 'id="form-appearance"' in html
    assert "Earn 3 downtime points for filling this in" in html
    assert "Earn 1 downtime point for filling this in" in html
    assert "for filling this in" not in login(game_master).get(url).content.decode()

    settings.appearance_bonus_points = 0
    settings.save()
    html = client.get(url).content.decode()
    assert "appearance-bonus" not in html
    assert "Earn 1 downtime point for filling this in" in html
    character.personality_bonus_given = True
    character.save()
    assert "for filling this in" not in client.get(url).content.decode()
    settings.appearance_bonus_points = 2
    settings.save()
    character.appearance_bonus_given = True
    character.save()
    assert "for filling this in" not in client.get(url).content.decode()


def test_optional_description_on_hub(login, player, game_master, character):
    character.setup_open = True
    character.save()
    url = setup.hub_url(character)
    response = login(player).get(url)
    step = next(row for row in response.context["steps"] if row.key == "describe")
    assert step.optional and not step.done
    assert step.label == "Describe your character: earn up to 2 downtime points"
    assert (
        step.url
        == reverse("characters:setup_about", args=[character.club.slug, character.pk])
        + "#form-appearance"
    )
    assert step.url in response.content.decode()
    assert "earn up to" not in login(game_master).get(url).content.decode()
    character.bonds = "My family"
    character.save()
    after = login(player).get(url)
    assert next(row for row in after.context["steps"] if row.key == "describe").done
    assert after.context["progress"].left == response.context["progress"].left


@pytest.mark.parametrize(
    "field", ["height_in", "weight_lb", "physical_description", *PERSONALITY_FIELDS]
)
def test_one_field_completes_step(character, field):
    character.description = "A short story"
    assert not setup.describe_step(character, show_bonus=False).done
    setattr(character, field, 60 if field in ("height_in", "weight_lb") else "x")
    assert setup.describe_step(character, show_bonus=False).done

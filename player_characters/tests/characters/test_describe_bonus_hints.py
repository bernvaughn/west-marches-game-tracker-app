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


ABOUT = "characters:setup_about"
FULL_APPEARANCE = {"height_in": 60, "weight_lb": 150, "physical_description": "x" * 20}
FULL_PERSONALITY = {field: "y" * 10 for field in PERSONALITY_FIELDS}


def _fill(character, values):
    for name, value in values.items():
        setattr(character, name, value)
    character.save()


def _step(login, player, character):
    character.setup_open = True
    character.save()
    response = login(player).get(setup.hub_url(character))
    return next(row for row in response.context["steps"] if row.key == "describe"), response


@pytest.mark.story("U2484")
@pytest.mark.parametrize(
    ("values", "text", "anchor", "label"),
    [
        (
            {},
            "Still to do: appearance and personality. Earn up to 2 downtime points.",
            "appearance",
            True,
        ),
        (
            {"description": "Story"},
            "Still to do: appearance and personality. Earn up to 2 downtime points.",
            "appearance",
            True,
        ),
        (
            {"height_in": 60},
            "Still to do: appearance and personality. Earn up to 2 downtime points.",
            "appearance",
            True,
        ),
        (FULL_APPEARANCE, "Still to do: personality. Earn 1 downtime point.", "personality", True),
        (FULL_PERSONALITY, "Still to do: appearance. Earn 1 downtime point.", "appearance", True),
        ({**FULL_APPEARANCE, **FULL_PERSONALITY}, "", "appearance", False),
    ],
)
def test_describe_step_parts(login, player, game_master, character, values, text, anchor, label):
    _fill(character, values)
    step, response = _step(login, player, character)
    base = reverse(ABOUT, args=[character.club.slug, character.pk])
    assert step.optional
    assert step.done is (not text)
    assert step.url == f"{base}#form-{anchor}"
    assert step.label == ("Describe your character. " + text if text else "Describe your character")
    gm_step, _ = _step(login, game_master, character)
    assert "Earn" not in gm_step.label


@pytest.mark.story("U2484")
def test_describe_hub_keeps_progress(login, player, character):
    _, before = _step(login, player, character)
    _fill(character, {**FULL_APPEARANCE, **FULL_PERSONALITY})
    step, after = _step(login, player, character)
    assert step.done
    assert after.context["progress"].left == before.context["progress"].left


@pytest.mark.story("U2484")
def test_describe_bonus_off(login, player, character, club):
    SessionSettings.objects.create(club=club, appearance_bonus_points=0, personality_bonus_points=0)
    step, _ = _step(login, player, character)
    assert step.label == "Describe your character. Still to do: appearance and personality."

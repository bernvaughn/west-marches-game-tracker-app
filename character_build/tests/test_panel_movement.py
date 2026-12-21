"""Species movement on the character detail page."""

import pytest
from django.urls import reverse

from character_options.models import Species

pytestmark = [pytest.mark.django_db, pytest.mark.story("U849")]


def test_sheet_shows_species_movement(club, character, player, login):
    character.species_option = Species.objects.create(
        club=club,
        name="Water Genasi",
        speed=30,
        speeds={"climb": 0, "swim": "walk"},
        sizes=["medium"],
    )
    character.save()
    url = reverse("characters:detail", args=[club.slug, character.pk])
    response = login(player).get(url)
    assert response.status_code == 200
    body = response.content.decode()
    assert body.index("Speed:") < body.index("Swim:") < body.index("Climb:")
    assert body.count("30 ft") >= 2
    assert "0 ft" in body
    assert "Fly:" not in body
    assert "Equal to walking speed." in body
    assert "Size:" in body and "Medium" in body


def test_sheet_explains_swim_when_walking_speed_is_blank(club, character, player, login):
    character.species_option = Species.objects.create(
        club=club, name="Water Genasi", speeds={"swim": "walk"}
    )
    character.save()
    url = reverse("characters:detail", args=[club.slug, character.pk])
    response = login(player).get(url)
    assert response.status_code == 200
    assert "Equal to walking speed, which the club has not set." in response.content.decode()


@pytest.mark.parametrize(
    ("pick", "detail"),
    [("small", "Your pick: Small or Medium."), ("", "Pick a size on the character edit page.")],
)
def test_sheet_shows_size_choice(club, character, player, login, pick, detail):
    character.species_option = Species.objects.create(
        club=club, name="Human", sizes=["small", "medium"]
    )
    character.size = pick
    character.save()
    url = reverse("characters:detail", args=[club.slug, character.pk])
    response = login(player).get(url)
    assert response.status_code == 200
    body = response.content.decode()
    size = pick.title() or "Small or Medium"
    assert f"Size: <strong>{size}</strong>" in body
    assert detail in body

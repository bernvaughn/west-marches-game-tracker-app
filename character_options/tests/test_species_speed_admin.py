"""Walking speed on the club admin's species form."""

import pytest
from django.urls import reverse

from character_options.models import Species

pytestmark = [pytest.mark.django_db, pytest.mark.story("U825")]


@pytest.fixture(params=[False, True], ids=["page", "modal"])
def form_request(request):
    return ({"HTTP_HX_REQUEST": "true"}, 204) if request.param else ({}, 302)


def option_url(action, club, kind, *args):
    return reverse(f"character_options:{action}", args=[club.slug, kind, *args])


def test_create_species_with_speed(club, club_admin, login, form_request):
    headers, success = form_request
    client = login(club_admin)
    url = option_url("create", club, "species")

    response = client.get(url, **headers)
    assert response.status_code == 200
    assert b'name="speed"' in response.content
    assert b"Speed (feet)" in response.content

    assert client.post(url, {"name": "Elf", "speed": "30"}, **headers).status_code == success
    assert Species.objects.get(club=club, name="Elf").speed == 30


def test_edit_changes_and_clears_speed(club, club_admin, login, form_request):
    headers, success = form_request
    client = login(club_admin)
    species = Species.objects.create(club=club, name="Elf", speed=30)
    url = option_url("edit", club, "species", species.pk)

    assert b'name="speed" value="30"' in client.get(url, **headers).content
    for value, expected in [("120", 120), ("0", 0), ("", None)]:
        assert client.post(url, {"name": "Elf", "speed": value}, **headers).status_code == success
        species.refresh_from_db()
        assert species.speed == expected


@pytest.mark.parametrize("value", ["-1", "121"])
def test_invalid_speed_is_refused(club, club_admin, login, form_request, value):
    headers, success = form_request
    client = login(club_admin)
    species = Species.objects.create(club=club, name="Elf", speed=30)
    url = option_url("edit", club, "species", species.pk)

    response = client.post(url, {"name": "Elf", "speed": value}, **headers)
    assert response.status_code == (400 if success == 204 else 200)
    assert response.context["form"].has_error("speed")
    species.refresh_from_db()
    assert species.speed == 30


@pytest.mark.parametrize("kind", ["classes", "backgrounds"])
def test_other_kinds_have_no_speed(club, club_admin, login, form_request, kind):
    headers, _ = form_request
    response = login(club_admin).get(option_url("create", club, kind), **headers)
    assert response.status_code == 200
    assert "speed" not in response.context["form"].fields
    assert b'name="speed"' not in response.content


@pytest.mark.parametrize("who", ["game_master", "player"])
def test_non_admin_cannot_change_speed(club, request, login, who):
    client = login(request.getfixturevalue(who))
    species = Species.objects.create(club=club, name="Elf", speed=30)
    url = option_url("edit", club, "species", species.pk)

    assert client.get(url).status_code == 404
    assert client.post(url, {"name": "Elf", "speed": "40"}).status_code == 404
    species.refresh_from_db()
    assert species.speed == 30

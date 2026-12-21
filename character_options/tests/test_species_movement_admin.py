"""Sizes and swim, fly and climb speeds on the club admin's species form."""

import pytest
from django.urls import reverse

from character_options.models import Species

pytestmark = [pytest.mark.django_db, pytest.mark.story("U845")]


@pytest.fixture(params=[False, True], ids=["page", "modal"])
def form_request(request):
    return ({"HTTP_HX_REQUEST": "true"}, 204) if request.param else ({}, 302)


def option_url(action, club, kind, *args):
    return reverse(f"character_options:{action}", args=[club.slug, kind, *args])


def test_create_with_sizes_and_walk_speed(club, club_admin, login, form_request):
    headers, success = form_request
    client = login(club_admin)
    url = option_url("create", club, "species")

    content = client.get(url, **headers).content
    assert b'name="sizes"' in content
    assert b"Swim speed (feet)" in content
    assert b"Equal to walking speed" in content

    data = {"name": "Elf", "speed": "30", "sizes": ["medium", "small"], "swim_walk": "on"}
    assert client.post(url, data, **headers).status_code == success
    species = Species.objects.get(club=club, name="Elf")
    assert species.sizes == ["small", "medium"]
    assert species.speeds == {"swim": "walk"}


def test_edit_changes_and_clears(club, club_admin, login, form_request):
    headers, success = form_request
    client = login(club_admin)
    species = Species.objects.create(
        club=club, name="Elf", speed=30, sizes=["small"], speeds={"fly": 60, "climb": "walk"}
    )
    url = option_url("edit", club, "species", species.pk)

    form = client.get(url, **headers).context["form"]
    assert form["fly_speed"].value() == 60
    assert form["climb_walk"].value() is True

    data = {"name": "Elf", "sizes": ["large"], "swim_speed": "40", "fly_speed": "0"}
    assert client.post(url, data, **headers).status_code == success
    species.refresh_from_db()
    assert species.sizes == ["large"]
    assert species.speeds == {"swim": 40, "fly": 0}

    assert client.post(url, {"name": "Elf"}, **headers).status_code == success
    species.refresh_from_db()
    assert species.sizes == []
    assert species.speeds == {}


def test_number_and_walk_together_is_refused(club, club_admin, login, form_request):
    headers, success = form_request
    client = login(club_admin)
    species = Species.objects.create(club=club, name="Elf", sizes=["small"])
    url = option_url("edit", club, "species", species.pk)

    data = {"name": "Elf", "sizes": ["large"], "swim_speed": "30", "swim_walk": "on"}
    response = client.post(url, data, **headers)
    assert response.status_code == (400 if success == 204 else 200)
    assert response.context["form"].errors["swim_speed"] == [
        "Enter feet or tick Equal to walking speed, not both."
    ]
    species.refresh_from_db()
    assert species.sizes == ["small"]
    assert species.speeds == {}


def test_speed_over_120_is_refused(club, club_admin, login, form_request):
    headers, success = form_request
    client = login(club_admin)
    url = option_url("create", club, "species")

    response = client.post(url, {"name": "Elf", "climb_speed": "121"}, **headers)
    assert response.status_code == (400 if success == 204 else 200)
    assert response.context["form"].has_error("climb_speed")
    assert not Species.objects.filter(club=club, name="Elf").exists()


@pytest.mark.parametrize("kind", ["classes", "backgrounds"])
def test_other_kinds_have_no_fields(club, club_admin, login, form_request, kind):
    headers, _ = form_request
    response = login(club_admin).get(option_url("create", club, kind), **headers)
    fields = response.context["form"].fields
    assert not {"sizes", "swim_speed", "fly_walk", "climb_speed"} & set(fields)
    assert b'name="sizes"' not in response.content

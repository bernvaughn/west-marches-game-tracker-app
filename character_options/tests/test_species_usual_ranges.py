"""Usual height and weight ranges on a species (UPRNUM)."""

import pytest
from django.urls import reverse

from character_options.models import Species

pytestmark = [pytest.mark.django_db, pytest.mark.story("UPRNUM")]

RANGES = {
    "usual_height_min_in": "60",
    "usual_height_max_in": "76",
    "usual_weight_min_lb": "110",
    "usual_weight_max_lb": "250",
}


def _edit_url(club, row):
    return reverse(
        "character_options:edit",
        kwargs={"club_slug": club.slug, "kind": "species", "pk": row.pk},
    )


def _post(client, club, row, **extra):
    return client.post(_edit_url(club, row), {"name": row.name, **extra})


@pytest.fixture
def species(club):
    return Species.objects.create(club=club, name="Human", is_srd=True)


def test_admin_saves_and_clears_ranges(club, club_admin, login, species):
    response = _post(login(club_admin), club, species, **RANGES)
    assert response.status_code == 302
    species.refresh_from_db()
    assert (species.usual_height_min_in, species.usual_height_max_in) == (60, 76)
    assert (species.usual_weight_min_lb, species.usual_weight_max_lb) == (110, 250)
    _post(login(club_admin), club, species)
    species.refresh_from_db()
    assert species.usual_height_min_in is None
    assert species.usual_weight_max_lb is None


def test_edit_page_shows_fields_and_saved_values(club, club_admin, login, species):
    Species.objects.filter(pk=species.pk).update(usual_height_min_in=60, usual_height_max_in=76)
    html = login(club_admin).get(_edit_url(club, species)).content.decode()
    assert "Usual height and weight" in html
    assert "Lowest height (inches)" in html
    assert 'value="60"' in html


def test_create_saves_ranges(club, club_admin, login):
    url = reverse("character_options:create", kwargs={"club_slug": club.slug, "kind": "species"})
    login(club_admin).post(url, {"name": "Tall", **RANGES})
    row = Species.objects.for_club(club).get(name="Tall")
    assert row.usual_height_max_in == 76


def test_one_end_only_is_an_error(club, club_admin, login, species):
    response = _post(login(club_admin), club, species, usual_height_min_in="60")
    assert response.status_code == 200
    assert "Enter both the lowest and highest height, or neither." in response.content.decode()
    species.refresh_from_db()
    assert species.usual_height_min_in is None


def test_lowest_above_highest_is_an_error(club, club_admin, login, species):
    response = _post(
        login(club_admin),
        club,
        species,
        usual_weight_min_lb="300",
        usual_weight_max_lb="100",
    )
    assert "The lowest weight must not be above the highest." in response.content.decode()


def test_values_that_cannot_be_real_are_refused(club, club_admin, login, species):
    response = _post(
        login(club_admin),
        club,
        species,
        usual_height_min_in="0",
        usual_height_max_in="361",
    )
    assert response.status_code == 200
    species.refresh_from_db()
    assert species.usual_height_max_in is None


def test_gm_who_is_not_club_admin_gets_404(club, game_master, login, species):
    assert login(game_master).get(_edit_url(club, species)).status_code == 404


def test_range_edit_marks_srd_species_edited(club, club_admin, login, species):
    assert not species.srd_edited
    _post(login(club_admin), club, species, **RANGES)
    species.refresh_from_db()
    assert species.srd_edited

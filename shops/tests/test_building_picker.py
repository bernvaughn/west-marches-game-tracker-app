import pytest
from bs4 import BeautifulSoup
from django.urls import reverse

from shops.buildings import Building

pytestmark = pytest.mark.django_db

HX = {"HTTP_HX_REQUEST": "true"}


def _url(name, club, *args):
    return reverse(f"shops:{name}", args=[club.slug, *args])


@pytest.fixture
def admin_client(login, club_admin):
    return login(club_admin)


def _building_radios(html):
    soup = BeautifulSoup(html, "html.parser")
    return soup.select('input[type="radio"][name="building"]')


@pytest.mark.story("U245")
def test_shop_form_lists_all_buildings(admin_client, club):
    resp = admin_client.get(_url("manage_create", club))
    assert resp.status_code == 200
    radios = _building_radios(resp.content.decode())
    assert len(radios) == len(Building.choices)
    soup = BeautifulSoup(resp.content.decode(), "html.parser")
    for key, _label in Building.choices:
        assert soup.select_one(f"label.wm-building-option .wm-building--{key}")

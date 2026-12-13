import pytest
from bs4 import BeautifulSoup
from django.urls import reverse

from downtime.models import DowntimeAction
from shops.buildings import Building

pytestmark = pytest.mark.django_db

HX = {"HTTP_HX_REQUEST": "true"}


def _url(name, club, *args):
    return reverse(f"downtime:{name}", args=[club.slug, *args])


@pytest.fixture
def admin_client(login, club_admin):
    return login(club_admin)


def _action_post(building=None, **over):
    data = {
        "name": "Fishing",
        "description": "Cast a line.",
        "cost": "2",
        "start_date": "",
        "end_date": "",
        "entries-TOTAL_FORMS": "1",
        "entries-INITIAL_FORMS": "0",
        "entries-MIN_NUM_FORMS": "0",
        "entries-MAX_NUM_FORMS": "1000",
        "entries-0-label": "Trout",
        "entries-0-weight": "3",
        "entries-0-order": "0",
        "entries-0-coins_pp": "",
        "entries-0-coins_gp": "",
        "entries-0-coins_sp": "",
        "entries-0-coins_cp": "",
        "entries-0-items-TOTAL_FORMS": "0",
        "entries-0-items-INITIAL_FORMS": "0",
        "entries-0-items-MIN_NUM_FORMS": "0",
        "entries-0-items-MAX_NUM_FORMS": "1000",
    }
    data.update(over)
    if building is not None:
        data["building"] = building
    return data


def _building_radios(html):
    soup = BeautifulSoup(html, "html.parser")
    return soup.select('input[type="radio"][name="building"]')


def _checked_value(html):
    for radio in _building_radios(html):
        if radio.has_attr("checked"):
            return radio.get("value")
    return None


@pytest.mark.story("U245")
def test_new_action_form_lists_all_buildings_default_inn(admin_client, club):
    resp = admin_client.get(_url("action_new", club))
    assert resp.status_code == 200
    radios = _building_radios(resp.content.decode())
    assert len(radios) == len(Building.choices)
    assert _checked_value(resp.content.decode()) == Building.INN.value
    soup = BeautifulSoup(resp.content.decode(), "html.parser")
    for key, _label in Building.choices:
        assert soup.select_one(f"label.wm-building-option .wm-building--{key}")


@pytest.mark.story("U245")
def test_post_saves_chosen_building(admin_client, club):
    resp = admin_client.post(_url("action_new", club), _action_post(building=Building.TOWER.value))
    assert resp.status_code == 302, resp.content.decode()
    assert DowntimeAction.objects.get().building == Building.TOWER.value


@pytest.mark.story("U245")
def test_post_blank_saves_default_inn(admin_client, club):
    resp = admin_client.post(_url("action_new", club), _action_post())
    assert resp.status_code == 302, resp.content.decode()
    assert DowntimeAction.objects.get().building == Building.INN.value


@pytest.mark.story("U245")
def test_edit_shows_stored_building(admin_client, club, action):
    action.building = Building.SMITHY.value
    action.save()
    resp = admin_client.get(_url("action_edit", club, action.pk))
    assert resp.status_code == 200
    assert _checked_value(resp.content.decode()) == Building.SMITHY.value


@pytest.mark.story("U245")
def test_bad_building_key_is_form_error(admin_client, club):
    resp = admin_client.post(_url("action_new", club), _action_post(building="not_a_building"))
    assert resp.status_code == 200
    assert "building" in resp.context["form"].errors
    assert not DowntimeAction.objects.exists()


@pytest.mark.story("U245")
def test_clean_building_blank_returns_inn(club):
    from downtime.forms import DowntimeActionForm

    form = DowntimeActionForm(
        data={"name": "x", "description": "d", "cost": "1", "building": ""},
        club=club,
        instance=DowntimeAction(club=club),
    )
    assert form.is_valid(), form.errors
    assert form.cleaned_data["building"] == Building.INN.value

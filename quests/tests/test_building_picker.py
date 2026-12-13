import pytest
from bs4 import BeautifulSoup
from django.urls import reverse

from quests.models import Quest
from shops.buildings import Building

pytestmark = pytest.mark.django_db

HX = {"HTTP_HX_REQUEST": "true"}


def _url(name, club, *args):
    return reverse(f"quests:{name}", args=[club.slug, *args])


@pytest.fixture
def admin_client(login, club_admin):
    return login(club_admin)


def _quest_post(building=None, **over):
    data = {
        "name": "Test quest",
        "description": "d",
        "req-TOTAL_FORMS": "1",
        "req-INITIAL_FORMS": "0",
        "req-0-item": "",
        "req-0-quantity": "1",
        "rew-TOTAL_FORMS": "1",
        "rew-INITIAL_FORMS": "0",
        "rew-0-item": "",
        "rew-0-quantity": "0",
        "rew-0-coins_pp": "",
        "rew-0-coins_gp": "",
        "rew-0-coins_sp": "",
        "rew-0-coins_cp": "5",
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


@pytest.mark.story("U244")
def test_new_quest_form_lists_all_buildings_default_guild_hall(admin_client, club, item):
    resp = admin_client.get(_url("create", club))
    assert resp.status_code == 200
    radios = _building_radios(resp.content.decode())
    assert len(radios) == len(Building.choices)
    assert _checked_value(resp.content.decode()) == Building.GUILD_HALL.value
    soup = BeautifulSoup(resp.content.decode(), "html.parser")
    for key, _label in Building.choices:
        assert soup.select_one(f"label.wm-building-option .wm-building--{key}")


@pytest.mark.story("U244")
def test_new_quest_modal_lists_all_buildings_default_guild_hall(admin_client, club, item):
    resp = admin_client.get(_url("create", club), **HX)
    assert resp.status_code == 200
    radios = _building_radios(resp.content.decode())
    assert len(radios) == len(Building.choices)
    assert _checked_value(resp.content.decode()) == Building.GUILD_HALL.value


@pytest.mark.story("U244")
def test_post_saves_chosen_building(admin_client, club, item):
    resp = admin_client.post(
        _url("create", club),
        _quest_post(building=Building.SMITHY.value, **{"req-0-item": item.pk}),
    )
    assert resp.status_code == 302, resp.content.decode()
    assert Quest.objects.get().building == Building.SMITHY.value


@pytest.mark.story("U244")
def test_post_blank_saves_default_guild_hall(admin_client, club, item):
    resp = admin_client.post(_url("create", club), _quest_post(**{"req-0-item": item.pk}))
    assert resp.status_code == 302, resp.content.decode()
    assert Quest.objects.get().building == Building.GUILD_HALL.value


@pytest.mark.story("U244")
def test_edit_shows_stored_building(admin_client, club, quest, item):
    quest.building = Building.TOWER.value
    quest.save()
    resp = admin_client.get(_url("edit", club, quest.pk))
    assert resp.status_code == 200
    assert _checked_value(resp.content.decode()) == Building.TOWER.value


@pytest.mark.story("U244")
def test_bad_building_key_is_form_error(admin_client, club, item):
    resp = admin_client.post(
        _url("create", club),
        _quest_post(building="not_a_building", **{"req-0-item": item.pk}),
    )
    assert resp.status_code == 200
    assert "building" in resp.context["form"].errors
    assert not Quest.objects.exists()


@pytest.mark.story("U244")
def test_clean_building_blank_returns_guild_hall(club):
    from quests.forms import QuestForm

    form = QuestForm(
        data={"name": "x", "description": "d", "building": ""},
        club=club,
        instance=Quest(club=club),
    )
    assert form.is_valid(), form.errors
    assert form.cleaned_data["building"] == Building.GUILD_HALL.value

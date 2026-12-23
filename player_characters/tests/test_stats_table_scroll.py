import pytest
from bs4 import BeautifulSoup
from django.urls import reverse
from conftest import club, player, game_master, club_admin, login

@pytestmark = [
    pytest.mark.story("U905"),
    pytest.mark.django_db,
]

def test_stats_page_table_scroll(club_admin, player, login):
    from player_characters.models import Character
    character = Character.objects.create(club=club, name="Test Character", player=player, level=1)
    response = game_master.get(reverse("characters:stats", args=[club.slug]))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    table = soup.find(lambda tag: tag.name == "table" and "wm-table--compact" in tag.get("class", ""))
    assert table is not None, "No table with class 'wm-table--compact' found on stats page"
    assert table.find_parent(class_="wm-table-scroll") is not None, "Table missing .wm-table-scroll ancestor"

def test_starting_equipment_templates_table_scroll(club_admin, login):
    from starting_equipment.models import StartingEquipmentTemplate
    template = StartingEquipmentTemplate.objects.create(club=club, name="Test Template", is_active=False)
    response = club_admin.get(reverse("starting_equipment:templates", args=[club.slug]))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    table = soup.find(lambda tag: tag.name == "table" and "table-striped" in tag.get("class", "") and "align-middle" in tag.get("class", ""))
    assert table is not None, "No table with classes 'table table-striped align-middle' found on templates page"
    assert table.find_parent(class_="wm-table-scroll") is not None, "Table missing .wm-table-scroll ancestor"
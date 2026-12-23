import pytest
from bs4 import BeautifulSoup
from django.urls import reverse

pytestmark = [
    pytest.mark.story("U905"),
    pytest.mark.django_db,
]


def test_stats_page_table_scroll(club, game_master, login):
    from accounts.models import Membership
    from player_characters.models import Character

    owner = Membership.objects.get(user=game_master, club=club)
    Character.objects.create(club=club, owner=owner, name="Test Character", level=1)
    response = login(game_master).get(reverse("characters:stats", args=[club.slug]))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    table = soup.find(
        lambda tag: tag.name == "table" and "wm-table--compact" in tag.get("class", "")
    )
    assert table is not None, "No table with class 'wm-table--compact' found on stats page"
    assert table.find_parent(class_="wm-table-scroll") is not None, (
        "Table missing .wm-table-scroll ancestor"
    )


def test_starting_equipment_templates_table_scroll(club, club_admin, login):
    from starting_equipment.models import StartingEquipmentTemplate

    StartingEquipmentTemplate.objects.create(club=club, name="Test Template", is_active=False)
    response = login(club_admin).get(reverse("starting_equipment:templates", args=[club.slug]))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    table = soup.find(
        lambda tag: (
            tag.name == "table"
            and "table-striped" in tag.get("class", [])
            and "align-middle" in tag.get("class", [])
        )
    )
    assert table is not None, (
        "No table with classes 'table table-striped align-middle' found on templates page"
    )
    assert table.find_parent(class_="wm-table-scroll") is not None, (
        "Table missing .wm-table-scroll ancestor"
    )


def test_starting_equipment_template_detail_table_scroll(club, club_admin, login):
    from starting_equipment.models import (
        MagicEntitlement,
        StartingEquipmentLevelCoins,
        StartingEquipmentTemplate,
    )

    template = StartingEquipmentTemplate.objects.create(
        club=club, name="Test Template", is_active=False
    )
    StartingEquipmentLevelCoins.objects.create(template=template, level=1, coins_cp=1000)
    MagicEntitlement.objects.create(
        template=template, min_level=2, max_level=4, rarity="common", count=1
    )
    response = login(club_admin).get(
        reverse("starting_equipment:template_detail", args=[club.slug, template.pk])
    )
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    # Level Coins table
    table = soup.find(
        lambda tag: (
            tag.name == "table"
            and "table-sm" in tag.get("class", [])
            and tag.find("th", string="Level")
        )
    )
    assert table is not None, "No Level Coins table found on template detail page"
    assert table.find_parent(class_="wm-table-scroll") is not None, (
        "Level Coins table missing .wm-table-scroll ancestor"
    )
    # Magic Item Entitlements table
    table = soup.find(
        lambda tag: (
            tag.name == "table"
            and "table-sm" in tag.get("class", [])
            and tag.find("th", string="Levels")
        )
    )
    assert table is not None, "No Magic Item Entitlements table found on template detail page"
    assert table.find_parent(class_="wm-table-scroll") is not None, (
        "Magic Item Entitlements table missing .wm-table-scroll ancestor"
    )

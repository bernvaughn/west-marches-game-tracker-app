import pytest
from django.urls import reverse

from player_characters.appearance import format_height, format_weight

pytestmark = pytest.mark.story("U2416")


@pytest.mark.parametrize(
    ("inches", "text"),
    [(62, "5 ft 2 in"), (60, "5 ft"), (11, "11 in"), (0, "0 in"), (None, "")],
)
def test_format_height(inches, text):
    assert format_height(inches) == text


@pytest.mark.parametrize(("lb", "text"), [(150, "150 lb"), (5000, "5,000 lb"), (None, "")])
def test_format_weight(lb, text):
    assert format_weight(lb) == text


def sheet(character):
    return reverse("characters:detail", args=[character.club.slug, character.pk])


def test_member_sees_line_then_description(login, other_player, character):
    character.height_in, character.weight_lb = 62, 150
    character.physical_description = "Blue eyes"
    character.save()
    html = login(other_player).get(sheet(character)).content.decode()
    assert ">Appearance<" in html
    assert html.index("5 ft 2 in · 150 lb") < html.index("Blue eyes")


@pytest.mark.parametrize(
    ("height", "weight", "line"), [(62, None, "5 ft 2 in"), (None, 150, "150 lb")]
)
def test_one_value_only(login, other_player, character, height, weight, line):
    character.height_in, character.weight_lb = height, weight
    character.save()
    html = login(other_player).get(sheet(character)).content.decode()
    assert f'id="sheet-appearance-line">{line}</p>' in html
    assert "·" not in html.split("sheet-appearance-line")[1].split("</p>")[0]
    assert "sheet-physical-text" not in html


def test_nothing_set_no_box(login, player, other_player, character):
    html = login(other_player).get(sheet(character)).content.decode()
    assert "sheet-physical-description" not in html
    assert "Add height, weight or a description" not in html
    owner_html = login(player).get(sheet(character)).content.decode()
    assert "Add height, weight or a description" in owner_html
    assert "sheet-physical-description" not in owner_html


def test_prints_do_not_show_line(login, club, player, character):
    character.height_in, character.weight_lb = 62, 150
    character.save()
    client = login(player)
    slip = reverse("characters:slips_print", args=[club.slug]) + f"?characters={character.pk}"
    pack = reverse("characters:print_session_pack", args=[club.slug, character.pk])
    table = reverse("play_tracker:table_sheet", args=[club.slug, character.pk])
    for address in (slip, pack, table):
        html = client.get(address).content.decode()
        assert "5 ft 2 in" not in html
        assert "150 lb" not in html

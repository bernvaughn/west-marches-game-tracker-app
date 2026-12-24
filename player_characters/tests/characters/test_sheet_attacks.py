import pytest

from items.models import Item
from ledger.services import Line, record

from .test_sheet import sheet, u  # noqa: F401

pytestmark = pytest.mark.story("U1037")


def _panel(client, club, sheet):  # noqa: F811
    html = client.get(u("characters:detail", club, sheet.pk)).content.decode()
    return html.split('id="sheet-tab-overview-panel"')[1].split('id="sheet-tab-abilities-panel"')[0]


def test_two_weapons_listed_after_combat(club, login, player, sheet):  # noqa: F811
    sheet.level = 1
    sheet.dexterity = 16
    sheet.save()
    for name, cat in (("Dagger", "simple_melee"), ("Heavy Mace", "martial_melee")):
        item = Item.objects.create(
            club=club, name=name, weapon_category=cat, damage_dice="1d4", damage_type="piercing"
        )
        record(sheet, "award", [Line(item=item, quantity=1)])
    panel = _panel(login(player), club, sheet)
    assert panel.index("sheet-combat") < panel.index("sheet-attacks") < panel.index("sheet-coins")
    assert "Dagger" in panel and "Heavy Mace" in panel
    assert "proficiency +" in panel


def test_no_weapon_no_box(club, login, player, sheet):  # noqa: F811
    assert "sheet-attacks" not in _panel(login(player), club, sheet)

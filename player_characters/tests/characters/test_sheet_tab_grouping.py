import pytest

from player_characters import sheet_sections, sheet_tabs


@pytest.mark.story("U822")
def test_app_registered_sections_have_tabs():
    assert not (sheet_sections._app_defaults.keys() - sheet_tabs.SECTION_TABS.keys())
    assert set(sheet_tabs.SECTION_TABS.values()) <= {
        sheet_tabs.TOP,
        *(tab.key for tab in sheet_tabs.TABS),
    }
    assert sheet_tabs.tab_for_section("unmapped") == "overview"


@pytest.mark.story("U823")
@pytest.mark.parametrize(
    ("query", "section_keys", "active"),
    [
        ("spells", ["spells"], "spells"),
        ("spells", ["play", "player_notices"], "overview"),
        ("unknown", ["spells"], "overview"),
        ("top", ["player_notices"], "overview"),
        ("inventory", [], "inventory"),
    ],
)
def test_sheet_tab_links(rf, query, section_keys, active):
    path = "/club/characters/1/"
    request = rf.get(path, {"tab": query})
    tabs = sheet_tabs.sheet_tab_list(request, iter(section_keys))

    expected = ["overview", "abilities", "features", "inventory", "journal"]
    if "spells" in section_keys:
        expected.insert(3, "spells")
    assert [tab["key"] for tab in tabs] == expected
    assert [tab["key"] for tab in tabs if tab["active"]] == [active]
    assert [tab["url"] for tab in tabs] == [path, *(f"{path}?tab={key}" for key in expected[1:])]

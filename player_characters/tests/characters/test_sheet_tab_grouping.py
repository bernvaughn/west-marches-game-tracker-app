import re
from unittest.mock import patch

import pytest
from django.template import Engine, Template
from django.urls import reverse

from player_characters import sheet_sections, sheet_tabs
from player_characters.templatetags import character_tags


@pytest.mark.django_db
@pytest.mark.story("U822")
@pytest.mark.story("U823")
def test_sheet_tab_tags_on_character_detail(login, player, club, character, monkeypatch):
    client = login(player)
    url = reverse("characters:detail", args=[club.slug, character.pk])
    response = client.get(url)
    assert response.status_code == 200
    original = response.content.decode()

    engine = Engine.get_default()
    find_template = engine.find_template

    def find_detail_template(name, dirs=None, skip=None):
        template, origin = find_template(name, dirs, skip)
        if name == "player_characters/characters/detail.html":
            # Exercise the new tags through the real detail view before the UI uses them.
            source = template.source.replace(
                "{% sheet_sections %}",
                "{% sheet_sections %}"
                '<div id="overview-probe">{% sheet_sections tab="overview" %}</div>'
                '<div id="journal-probe">{% sheet_sections tab="journal" %}</div>'
                "{% sheet_tab_list as tabs %}"
                "{% for tab in tabs %}{% if tab.active %}"
                '<a id="active-tab" href="{{ tab.url }}">{{ tab.label }}</a>'
                "{% endif %}{% endfor %}",
            )
            template = Template(source, origin=origin, name=name, engine=engine)
        return template, origin

    monkeypatch.setattr(engine, "find_template", find_detail_template)
    with patch.object(
        character_tags, "get_sheet_sections", wraps=character_tags.get_sheet_sections
    ) as get_sections:
        response = client.get(url)
    assert response.status_code == 200
    assert get_sections.call_count == 1

    html = response.content.decode()
    before, probes = html.split('<div id="overview-probe">', 1)
    overview, probes = probes.split('</div><div id="journal-probe">', 1)
    journal, active_and_rest = probes.rsplit('</div><a id="active-tab"', 1)
    assert 'data-sheet-section="play"' in overview
    assert 'data-sheet-section="attendance_history"' in journal
    assert 'data-sheet-section="achievements"' in journal
    assert overview.count("data-sheet-section=") == 1
    assert journal.count("data-sheet-section=") == 2
    active, rest = active_and_rest.split("</a>", 1)
    assert active == f' href="{url}">Overview'
    pattern = r'data-sheet-section="([^"]+)"'
    assert re.findall(pattern, before + rest) == re.findall(pattern, original)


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

import re
from dataclasses import replace
from unittest.mock import patch

import pytest
from django.urls import reverse

from player_characters import sheet_sections
from player_characters.views import characters as characters_view

PANELS = ("overview", "abilities", "features", "inventory", "journal")


pytestmark = pytest.mark.sheet_lazy


@pytest.fixture
def url(club, character):
    return reverse("characters:detail", args=[club.slug, character.pk])


@pytest.fixture
def owner_client(login, player):
    return login(player)


@pytest.fixture
def caster(monkeypatch):
    spells = replace(
        sheet_sections._sections["spells"],
        template="components/empty_state.html",
        context_fn=lambda request, character: {"text": "Spell probe", "compact": True},
        visible_fn=None,
    )
    monkeypatch.setitem(sheet_sections._sections, "spells", spells)


def _panel(html, key):
    match = re.search(rf'<div role="tabpanel" id="sheet-tab-{key}-panel"[^>]*>', html)
    assert match, key
    start = match.end()
    rest = html[start:]
    end = re.search(r'<div role="tabpanel"|</article>', rest)
    return match.group(0), rest[: end.start()]


def _shown(html):
    return [key for key in (*PANELS, "spells") if _is_shown(html, key)]


def _is_shown(html, key):
    if f'id="sheet-tab-{key}-panel"' not in html:
        return False
    return " hidden" not in _panel(html, key)[0]


@pytest.mark.django_db
@pytest.mark.story("U822")
def test_bare_url_opens_overview_and_hides_other_panels(owner_client, url):
    response = owner_client.get(url)
    html = response.content.decode()
    assert response.status_code == 200
    assert _shown(html) == ["overview"]
    assert 'id="sheet-tab-spells"' not in html
    assert "Spells" not in re.search(r'role="tablist".*?</div>', html, re.S).group(0)


@pytest.mark.django_db
@pytest.mark.story("U823")
@pytest.mark.parametrize("key", ["abilities", "features", "inventory", "journal"])
def test_tab_param_opens_that_panel(owner_client, url, key):
    html = owner_client.get(url, {"tab": key}).content.decode()
    assert _shown(html) == [key]
    assert f'id="sheet-tab-{key}" href="{url}?tab={key}"' in html
    assert re.search(rf'id="sheet-tab-{key}"[^>]*aria-selected="true"', html)


@pytest.mark.django_db
@pytest.mark.story("U823")
@pytest.mark.parametrize("query", ["nope", "spells", "top", ""])
def test_unknown_or_unavailable_tab_opens_overview(owner_client, url, query):
    html = owner_client.get(url, {"tab": query}).content.decode()
    assert _shown(html) == ["overview"]


@pytest.mark.django_db
@pytest.mark.story("U822")
@pytest.mark.story("U823")
def test_caster_gets_a_spells_tab(owner_client, url, caster):
    html = owner_client.get(url, {"tab": "spells"}).content.decode()
    assert _shown(html) == ["spells"]
    assert "Spell probe" in _panel(html, "spells")[1]
    assert "Spell probe" not in _panel(html, "overview")[1]


@pytest.mark.django_db
@pytest.mark.story("U822")
def test_cards_sit_in_their_tab(owner_client, url):
    homes = {
        "overview": ['id="sheet-combat"', 'id="sheet-coins"', 'id="sheet-description"'],
        "abilities": ['id="sheet-abilities"'],
        "features": ['id="sheet-features'],
        "inventory": ['id="sheet-inventory"', 'id="sheet-magic-slots"'],
        "journal": ['id="sheet-ledger"'],
    }
    for key, markers in homes.items():
        body = owner_client.get(url, {"tab": key, "panel": "1"}).content.decode()
        for marker in markers:
            assert body.count(marker) == 1, (key, marker)
            for other in homes:
                if other != key:
                    page = owner_client.get(url, {"tab": other, "panel": "1"}).content.decode()
                    assert marker not in page, (key, other, marker)


@pytest.mark.django_db
@pytest.mark.story("U822")
@pytest.mark.parametrize("key", ["overview", "abilities", "features", "inventory", "journal"])
def test_toolbar_stays_below_sheet_on_every_tab(login, game_master, url, key):
    html = login(game_master).get(url, {"tab": key}).content.decode()
    toolbar = html[html.index("</article>") :]
    assert 'role="toolbar"' in toolbar
    toolbar = toolbar[toolbar.index('role="toolbar"') :]
    for label in ("Edit", "Adjust", "Consume", "History", "Print", "More"):
        assert re.search(rf">\s*(<svg.*?</svg>\s*)?{label}\s*<", toolbar, re.S), label


@pytest.mark.django_db
@pytest.mark.story("U822")
def test_sections_are_loaded_once(owner_client, url):
    with patch.object(
        characters_view, "get_sheet_sections", wraps=characters_view.get_sheet_sections
    ) as get_sections:
        assert owner_client.get(url).status_code == 200
    assert get_sections.call_count == 1


@pytest.mark.django_db
@pytest.mark.story("U824")
def test_panels_are_labelled_by_their_tabs(owner_client, url):
    html = owner_client.get(url).content.decode()
    for key in PANELS:
        opening = _panel(html, key)[0]
        assert f'aria-labelledby="sheet-tab-{key}"' in opening
        assert 'role="tabpanel"' in opening
        assert re.search(
            rf'role="tab" id="sheet-tab-{key}"[^>]*aria-controls="sheet-tab-{key}-panel"', html
        )

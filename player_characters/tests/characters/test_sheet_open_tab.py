import re
from dataclasses import replace
from unittest.mock import patch

import pytest
from django.urls import reverse

from player_characters import sheet_context, sheet_sections

KEYS = ("overview", "abilities", "features", "inventory", "journal")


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


def _text(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


def _panel_html(html, key):
    start = html.index(f'id="sheet-tab-{key}-panel"')
    start = html.rindex("<div", 0, start)
    rest = html[start + 4 :]
    end = re.search(r'<div role="tabpanel"|</article>', rest)
    return html[start : start + 4 + end.start()]


@pytest.mark.django_db
@pytest.mark.story("U980")
def test_full_get_holds_the_open_panel_and_placeholders(owner_client, url):
    html = owner_client.get(url, {"tab": "abilities"}).content.decode()
    assert 'id="sheet-abilities"' in html
    assert 'id="sheet-combat"' not in html
    for key in ("overview", "features", "inventory", "journal"):
        opening = re.search(rf'<div role="tabpanel" id="sheet-tab-{key}-panel"[^>]*>', html).group(
            0
        )
        assert f'hx-get="{url}?tab={key}&amp;panel=1"' in opening
        assert 'hx-trigger="wm:tab-show once"' in opening
        assert 'hx-swap="outerHTML"' in opening
        assert 'hx-disinherit="*"' in opening
        assert " hidden" in opening
        assert html.count(f'id="sheet-tab-{key}-panel"') == 1


@pytest.mark.django_db
@pytest.mark.story("U980")
@pytest.mark.parametrize("key", KEYS)
def test_panel_reply_is_only_that_panel(owner_client, url, key):
    response = owner_client.get(url, {"tab": key, "panel": "1"})
    html = response.content.decode()
    assert response.status_code == 200
    assert html.lstrip().startswith('<div role="tabpanel"') or '<div role="tabpanel"' in html
    assert f'id="sheet-tab-{key}-panel"' in html
    assert html.count('role="tabpanel"') == 1
    assert "<article" not in html
    assert 'role="tablist"' not in html


@pytest.mark.django_db
@pytest.mark.story("U980")
@pytest.mark.parametrize("who", ["owner", "gm"])
@pytest.mark.parametrize("key", KEYS)
def test_panel_text_matches_the_full_page(login, player, game_master, url, who, key):
    client = login(player if who == "owner" else game_master)
    full = client.get(url, {"tab": key}).content.decode()
    panel = client.get(url, {"tab": key, "panel": "1"}).content.decode()
    assert _text(panel) == _text(_panel_html(full, key))


@pytest.mark.django_db
@pytest.mark.story("U980")
def test_panel_checks_access(login, other_player, club, other_club, foreign_character, url):
    response = login(other_player).get(url, {"tab": "overview", "panel": "1"})
    assert response.status_code == 403
    foreign = reverse("characters:detail", args=[club.slug, foreign_character.pk])
    assert login(other_player).get(foreign, {"tab": "overview", "panel": "1"}).status_code == 404


@pytest.mark.django_db
@pytest.mark.story("U980")
@pytest.mark.parametrize("query", ["nope", "spells", "", "top"])
def test_panel_for_a_hidden_tab_is_404(owner_client, url, query):
    assert owner_client.get(url, {"tab": query, "panel": "1"}).status_code == 404


@pytest.mark.django_db
@pytest.mark.story("U980")
def test_spells_tab_shows_only_for_a_caster(owner_client, url, caster):
    html = owner_client.get(url).content.decode()
    assert 'id="sheet-tab-spells-panel"' in html
    panel = owner_client.get(url, {"tab": "spells", "panel": "1"})
    assert panel.status_code == 200
    assert "Spell probe" in panel.content.decode()


@pytest.mark.django_db
@pytest.mark.story("U980")
def test_non_caster_has_no_spells_tab(owner_client, url):
    assert 'id="sheet-tab-spells' not in owner_client.get(url).content.decode()


@pytest.mark.django_db
@pytest.mark.story("U980")
def test_only_the_open_tab_runs_its_context(owner_client, url):
    ran = []
    originals = dict(sheet_context.TAB_CONTEXTS_BY_KEY)
    wrapped = {key: _counting(fn, key, ran) for key, fn in originals.items()}
    with patch.dict(sheet_context.TAB_CONTEXTS_BY_KEY, wrapped):
        assert owner_client.get(url, {"tab": "inventory"}).status_code == 200
    assert ran == ["inventory"]


def _counting(fn, key, ran):
    def wrapper(*args, **kwargs):
        ran.append(key)
        return fn(*args, **kwargs)

    return wrapper


@pytest.mark.django_db
@pytest.mark.story("U980")
def test_sections_of_other_tabs_do_not_run(owner_client, url):
    section = sheet_sections._sections["armor_class"]
    seen = []

    def spy(request, character):
        seen.append(character.pk)
        return section.context_fn(request, character)

    with patch.dict(sheet_sections._sections, {"armor_class": replace(section, context_fn=spy)}):
        owner_client.get(url, {"tab": "overview"})
        assert seen == []
        owner_client.get(url, {"tab": "abilities"})
        assert len(seen) == 1

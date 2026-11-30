"""Tests for the keyboard shortcuts registry and resolved list.

Covers:
- Every shortcut action has a handler in static/js/shortcuts.js.
- Keys are unique across SHORTCUTS.
- shortcuts_for(request) returns the right shortcuts per role.
- Every listed nav URL resolves (never 404).
- The help modal markup, footer link, and palette hint are present in templates.

Run with: uv run pytest accounts/tests/test_shortcuts.py
"""

import re
from pathlib import Path

import pytest
from django.test import RequestFactory

from accounts.keyboard_shortcuts import SHORTCUTS, shortcuts_for

pytestmark = pytest.mark.django_db

EXPECTED_ACTIONS = {"nav", "nextItem", "prevItem", "commandPalette", "help"}


def _handlers_in_js():
    """Return the set of handler keys defined in shortcuts.js HANDLERS."""
    js = Path(__file__).resolve().parents[2] / "static" / "js" / "shortcuts.js"
    text = js.read_text()
    # Handler methods look like:  name(shortcut, e) {
    keys = re.findall(r"^\s+(\w+)\s*\(shortcut, e\)\s*\{", text, re.MULTILINE)
    return set(keys)


def _make_request(user, club=None, path="/c/club-a/"):
    """Build a request-like object with user, club, and membership attributes."""
    from accounts.models import Membership

    factory = RequestFactory()
    request = factory.get(path)
    request.user = user
    request.club = club
    if club is not None:
        request.membership = Membership.objects.filter(user=user, club=club).first()
    else:
        request.membership = None
    return request


def test_every_action_has_handler():
    """Every shortcut action must have a corresponding handler in shortcuts.js."""
    handlers = _handlers_in_js()
    for sc in SHORTCUTS:
        assert sc.action in handlers, (
            f"action {sc.action!r} for {sc.id} has no handler in shortcuts.js"
        )


def test_keys_are_unique():
    """No key may be assigned to two different shortcuts."""
    seen = {}
    for sc in SHORTCUTS:
        for key in sc.keys:
            assert key not in seen, f"key {key!r} used by both {seen[key]} and {sc.id}"
            seen[key] = sc.id


def test_shortcuts_on_club_page_player(login, club, player):
    """On a club page a player gets all nav shortcuts with resolved URLs."""
    request = _make_request(player, club)
    result = shortcuts_for(request)

    by_id = {sc["id"]: sc for sc in result}
    for sc_id in ("home", "character", "map", "quests", "shops", "downtime"):
        assert sc_id in by_id, f"player missing {sc_id}"
        assert by_id[sc_id]["url"] is not None, f"{sc_id} has no URL"

    # j/k need list items (not shown/hidden depending on page content)
    assert "next_item" in by_id
    assert "prev_item" in by_id

    # ? is always available
    assert "help" in by_id

    # / only when signed in
    assert "command_palette" in by_id


def test_shortcuts_off_club_page(login, player):
    """Off a club page, nav shortcuts are omitted but ? remains."""
    request = _make_request(player, club=None, path="/")
    result = shortcuts_for(request)

    ids = {sc["id"] for sc in result}
    # No nav shortcuts off a club page
    for sc_id in ("home", "character", "map", "quests", "shops", "downtime"):
        assert sc_id not in ids, f"{sc_id} should not appear off club page"
    # ? still works (no URL, always available)
    assert "help" in ids
    # / works when signed in (needs_user), even off club
    assert "command_palette" in ids


def test_shortcuts_game_master(login, club, game_master):
    """A GM sees the same shortcuts as a player on a club page."""
    request = _make_request(game_master, club)
    result = shortcuts_for(request)

    by_id = {sc["id"]: sc for sc in result}
    for sc_id in ("home", "character", "map", "quests", "shops", "downtime"):
        assert sc_id in by_id, f"GM missing {sc_id}"
        assert by_id[sc_id]["url"] is not None, f"GM {sc_id} has no URL"


def test_shortcuts_club_admin(login, club, club_admin):
    """A club admin sees the same shortcuts as a player on a club page."""
    request = _make_request(club_admin, club)
    result = shortcuts_for(request)

    by_id = {sc["id"]: sc for sc in result}
    for sc_id in ("home", "character", "map", "quests", "shops", "downtime"):
        assert sc_id in by_id, f"admin missing {sc_id}"
        assert by_id[sc_id]["url"] is not None, f"admin {sc_id} has no URL"


def test_shortcuts_non_member_superuser(login, club, site_admin):
    """A superuser who is not a club member: club_home hidden (gated by Dashboard),
    but character/map/quests/shops/downtime (check=None) still show."""
    request = _make_request(site_admin, club)
    result = shortcuts_for(request)

    by_id = {sc["id"]: sc for sc in result}
    # club_home is gated by Dashboard (is_member check) -> hidden for non-member
    assert "home" not in by_id, "non-member superuser should not see Home"
    # check=None entries still show
    for sc_id in ("character", "map", "quests", "shops", "downtime"):
        assert sc_id in by_id, f"non-member superuser missing {sc_id}"
        assert by_id[sc_id]["url"] is not None, f"{sc_id} has no URL"


def test_no_listed_url_returns_404(login, club, player):
    """Every nav shortcut URL on a club page returns 200 or 302-then-200, never 404."""
    client = login(player)
    request = _make_request(player, club)
    result = shortcuts_for(request)

    for sc in result:
        if sc["url"] is None:
            continue
        response = client.get(sc["url"], follow=True)
        assert response.status_code != 404, f"shortcut {sc['id']} URL {sc['url']} returned 404"


def test_modal_markup_in_partial():
    """The keyboard help modal has the right id and aria labels."""
    partial = Path(__file__).resolve().parents[2] / "templates" / "partials" / "keyboard_help.html"
    text = partial.read_text()
    assert 'id="wm-keyboard-help"' in text, "keyboard_help.html missing modal id"
    assert 'aria-labelledby="wm-keyboard-help-label"' in text, "missing aria-labelledby"
    assert "Keyboard shortcuts" in text, "missing title text"
    assert 'aria-label="Close"' in text, "missing close button aria-label"


def test_base_includes_keyboard_help():
    """base.html includes the keyboard_help partial and emits json_script."""
    base = Path(__file__).resolve().parents[2] / "templates" / "base.html"
    text = base.read_text()
    assert "keyboard_help.html" in text, "base.html missing keyboard_help include"
    assert 'json_script:"wm-keyboard-shortcuts"' in text, (
        "base.html missing json_script for shortcuts"
    )
    assert "data-wm-shortcut-home" not in text, "base.html still has old data-wm-shortcut-home"
    assert "data-wm-shortcut-character" not in text, (
        "base.html still has old data-wm-shortcut-character"
    )


def test_footer_link_hidden_on_narrow():
    """The footer Keyboard shortcuts link has d-none d-sm-inline (hidden at 390px)."""
    footer = Path(__file__).resolve().parents[2] / "templates" / "partials" / "site_footer.html"
    text = footer.read_text()
    assert "d-none d-sm-inline" in text, "footer link missing d-none d-sm-inline"
    assert "Keyboard shortcuts" in text, "footer missing Keyboard shortcuts link"


def test_palette_hint():
    """The command palette footer mentions the ? key and the Keyboard shortcuts popup."""
    palette = (
        Path(__file__).resolve().parents[2] / "templates" / "components" / "command_palette.html"
    )
    text = palette.read_text()
    assert "Press" in text and "?" in text and "keyboard shortcuts" in text, (
        "command palette missing ? hint"
    )

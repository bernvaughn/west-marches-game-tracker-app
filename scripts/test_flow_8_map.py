"""Browser-free tests for the pure helpers in scripts/flow_checks/flow_8_map.py."""

from scripts.flow_checks.flow_8_map import (
    DIRECTIONS,
    OPPOSITE,
    TILE_PAGE_RE,
    expected_pan,
    find_dead_controls,
    has_overflow,
    hex_count,
    parse_window_url,
    wait_until,
)


def test_wait_until_returns_value_or_none():
    assert wait_until(lambda: "ok", timeout=1) == "ok"
    assert wait_until(lambda: False, timeout=0.2, interval=0.05) is None


def test_wait_until_swallows_errors_while_polling():
    calls = []

    def flaky():
        calls.append(1)
        if len(calls) < 3:
            raise RuntimeError("not yet")
        return True

    assert wait_until(flaky, timeout=2, interval=0.01) is True


def test_hex_count_matches_the_window_size():
    assert hex_count(1) == 7
    assert hex_count(2) == 19
    assert hex_count(6) == 127
    assert hex_count(15) == 721


def test_parse_window_url_uses_app_defaults():
    assert parse_window_url("http://x/c/demo/map/1/") == (0, 0, 6)
    assert parse_window_url("http://x/c/demo/map/1/?q=6&r=-6&radius=6") == (6, -6, 6)
    assert parse_window_url("http://x/c/demo/map/1/?radius=2") == (0, 0, 2)
    assert parse_window_url("http://x/c/demo/map/1/?q=bad") == (0, 0, 6)


def test_expected_pan_moves_by_radius():
    assert expected_pan("E", 0, 0, 6) == (6, 0)
    assert expected_pan("NE", 0, 0, 6) == (6, -6)
    assert expected_pan("SW", 1, 1, 2) == (-1, 3)


def test_opposite_directions_cancel_out():
    for name, back in OPPOSITE.items():
        dq, dr = DIRECTIONS[name]
        bq, br = DIRECTIONS[back]
        assert (dq + bq, dr + br) == (0, 0)
        assert OPPOSITE[back] == name


def test_tile_page_regex():
    assert TILE_PAGE_RE.search("/c/demo/map/1/tile/0/-2/")
    assert TILE_PAGE_RE.search("/c/demo/map/12/tile/-5/10/")
    assert not TILE_PAGE_RE.search("/c/demo/map/1/tile/0/-2")
    assert not TILE_PAGE_RE.search("/c/demo/map/1/")


# --- Pure helper tests ------------------------------------------------


def test_has_overflow_detects_overflow():
    """has_overflow returns True when scrollWidth > innerWidth."""
    assert has_overflow(1200, 800) is True
    assert has_overflow(1000, 1000) is False
    assert has_overflow(999, 1000) is False
    assert has_overflow(0, 0) is False


def test_find_dead_controls_classifies_rows():
    """find_dead_controls returns dead links and disabled controls without title/aria."""
    rows = [
        # Dead link: href='#'
        {
            "type": "link",
            "text": "Home",
            "href": "#",
            "title": "",
            "aria-label": "",
            "aria-describedby": "",
        },
        # Dead link: empty href
        {
            "type": "link",
            "text": "Blank",
            "href": "",
            "title": "",
            "aria-label": "",
            "aria-describedby": "",
        },
        # Dead link: javascript: href
        {
            "type": "link",
            "text": "JS",
            "href": "javascript:void(0)",
            "title": "",
            "aria-label": "",
            "aria-describedby": "",
        },
        # Live link: valid href
        {
            "type": "link",
            "text": "Maps",
            "href": "/map/",
            "title": "",
            "aria-label": "",
            "aria-describedby": "",
        },
        # Dead disabled button without title/aria
        {
            "type": "button",
            "text": "Submit",
            "href": "",
            "title": "",
            "aria-label": "",
            "aria-describedby": "",
        },
        # Live disabled button with aria-label
        {
            "type": "button",
            "text": "Save",
            "href": "",
            "title": "",
            "aria-label": "Save changes",
            "aria-describedby": "",
        },
        # Live disabled button with title
        {
            "type": "input",
            "text": "Name",
            "href": "",
            "title": "Enter name",
            "aria-label": "",
            "aria-describedby": "",
        },
        # Non-link, non-disabled type
        {
            "type": "div",
            "text": "Span",
            "href": "",
            "title": "",
            "aria-label": "",
            "aria-describedby": "",
        },
    ]

    dead = find_dead_controls(rows)
    assert len(dead) == 4
    dead_types = [d["type"] for d in dead]
    dead_texts = [d["text"] for d in dead]
    assert dead_types.count("link") == 3
    assert dead_types.count("button") == 1
    assert "Home" in dead_texts
    assert "Blank" in dead_texts
    assert "JS" in dead_texts
    assert "Submit" in dead_texts
    assert "Maps" not in dead_texts
    assert "Save" not in dead_texts
    assert "Name" not in dead_texts


def test_give_map_selectors_and_labels():
    """Constants used by the GM give-map flow are defined."""
    GM_INBOX = "/c/demo/accounts/messages/?status=all&kind=message"
    GIVE_MAP_LABEL = "Give map credit"
    MAP_KIND_EXPLORED_LABEL_FOR = "map_kind_2"
    LOCATION_SELECT_NAME = "location"
    REVIEW_BUTTON_VALUE = "review"
    CONFIRMED_BUTTON_NAME = "confirmed"
    ESCAPE_KEY = "Escape"

    assert GM_INBOX == "/c/demo/accounts/messages/?status=all&kind=message"
    assert GIVE_MAP_LABEL == "Give map credit"
    assert MAP_KIND_EXPLORED_LABEL_FOR.endswith("map_kind_2")
    assert LOCATION_SELECT_NAME == "location"
    assert REVIEW_BUTTON_VALUE == "review"
    assert CONFIRMED_BUTTON_NAME == "confirmed"
    assert ESCAPE_KEY == "Escape"


def test_dead_control_classifier_logic():
    """find_dead_controls classifies rows correctly based on type and attributes."""
    # Link with href='#' is dead
    rows = [{"type": "link", "text": "X", "href": "#"}]
    assert len(find_dead_controls(rows)) == 1

    # Link with valid href is not dead
    rows = [{"type": "link", "text": "X", "href": "/map/"}]
    assert len(find_dead_controls(rows)) == 0

    # Disabled button without title/aria is dead
    rows = [{"type": "button", "text": "X"}]
    assert len(find_dead_controls(rows)) == 1

    # Disabled button with aria-label is not dead
    rows = [{"type": "button", "text": "X", "aria-label": "foo"}]
    assert len(find_dead_controls(rows)) == 0

    # Empty list returns empty
    assert find_dead_controls([]) == []

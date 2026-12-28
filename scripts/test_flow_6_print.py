"""Browser-free tests for the pure helpers in scripts/flow_checks/flow_6_print.py."""

import pytest

from scripts.flow_checks.flow_6_print import (
    class_line,
    count_pdf_pages,
    expected_sections,
    has_inline_handler,
    pack_flags,
    pack_url,
    print_origin,
    sheet_tab_path,
    table_sheet_class_line,
    year_from_path,
)


@pytest.mark.story("U358")
def test_class_line_reads_text_after_level():
    assert class_line("Level 3 \u00b7 Fighter 2 / Wizard 1 \u00b7 Human \u00b7 she/her") == (
        "Fighter 2 / Wizard 1"
    )


@pytest.mark.story("U358")
def test_class_line_handles_whitespace_and_missing_level():
    assert class_line("Level \u2014\n   \u00b7 Rogue \u00b7 Elf") == "Rogue"
    assert class_line("Level 2") == ""
    assert class_line("") == ""


@pytest.mark.story("U539")
def test_year_from_path():
    assert year_from_path("/c/demo/characters/4/year/2026/") == 2026
    assert year_from_path("/c/demo/characters/4/year/") is None
    assert year_from_path("") is None


class MockElement:
    """Mock Playwright element for testing has_inline_handler."""

    def __init__(self, attrs: dict[str, str]):
        self._attrs = attrs

    def get_attribute(self, name: str) -> str | None:
        return self._attrs.get(name)


def test_print_origin_chromium_stack():
    """Chromium stack format includes file paths."""
    stack = """Error
    at window.print (https://example.com/static/js/print_sheet.js:42:15)
    at HTMLButtonElement.<anonymous> (https://example.com/static/js/print_sheet.js:10:5)"""
    assert print_origin(stack) == "/static/js/print_sheet.js"


def test_print_origin_firefox_stack():
    """Firefox stack format includes file paths."""
    stack = """print@https://example.com/static/js/print_frame.js:25:3
handleSubmit@https://example.com/static/js/print_frame.js:10:5"""
    assert print_origin(stack) == "/static/js/print_frame.js"


def test_print_origin_inline_handler():
    """Inline handler (page URL) gives None."""
    stack = """Error
    at window.print (https://example.com/c/demo/characters/1/:1:1)
    at HTMLButtonElement.onclick (https://example.com/c/demo/characters/1/:1:1)"""
    assert print_origin(stack) is None


def test_print_origin_no_static_js():
    """Stack without /static/js/ gives None."""
    stack = """Error
    at window.print (https://example.com/some/other/path.js:1:1)"""
    assert print_origin(stack) is None


def test_print_origin_none():
    """None stack gives None."""
    assert print_origin(None) is None


def test_print_origin_empty():
    """Empty stack gives None."""
    assert print_origin("") is None


def test_count_pdf_pages_simple():
    """Count /Type /Page in a minimal PDF."""
    # Minimal PDF with 2 pages
    pdf = b"""%PDF-1.4
1 0 obj
<< /Type /Catalog /Pages 2 0 R >>
endobj
2 0 obj
<< /Type /Pages /Kids [3 0 R 5 0 R] /Count 2 >>
endobj
3 0 obj
<< /Type /Page /Parent 2 0 R >>
endobj
4 0 obj
<< /Type /Page /Parent 2 0 R >>
endobj
xref
0 5
0000000000 65535 f
trailer
<< /Size 5 /Root 1 0 R >>
startxref
%%EOF"""
    assert count_pdf_pages(pdf) == 2


def test_count_pdf_pages_zero():
    """Empty PDF gives 0."""
    assert count_pdf_pages(b"") == 0
    assert count_pdf_pages(b"%PDF-1.4\n%%EOF") == 0


def test_count_pdf_pages_not_pages():
    """Only count /Type /Page, not /Type /Pages."""
    pdf = b"""%PDF-1.4
1 0 obj
<< /Type /Catalog /Pages 2 0 R >>
endobj
2 0 obj
<< /Type /Pages /Count 1 >>
endobj
3 0 obj
<< /Type /Page /Parent 2 0 R >>
endobj
xref
0 4
0000000000 65535 f
trailer
<< /Size 4 /Root 1 0 R >>
startxref
%%EOF"""
    assert count_pdf_pages(pdf) == 1


def test_pack_flags_empty():
    """No query gives all zeros."""
    assert pack_flags("/path") == {"sheet": 0, "items": 0, "quests": 0, "map": 0}
    assert pack_flags("/path?") == {"sheet": 0, "items": 0, "quests": 0, "map": 0}


def test_pack_flags_parses_correctly():
    """Parse ?sheet=1&items=0&quests=1&map=0."""
    url = "/c/demo/characters/1/print-session-pack/?sheet=1&items=0&quests=1&map=0"
    assert pack_flags(url) == {"sheet": 1, "items": 0, "quests": 1, "map": 0}


def test_pack_flags_partial():
    """Partial query gives zeros for missing."""
    url = "/path?sheet=1&map=1"
    assert pack_flags(url) == {"sheet": 1, "items": 0, "quests": 0, "map": 1}


def test_pack_url_builds_correctly():
    """Build URL with flags."""
    assert (
        pack_url("/path", sheet=1, items=0, quests=1, map=0)
        == "/path?sheet=1&items=0&quests=1&map=0"
    )
    assert (
        pack_url("/path", sheet=1, items=1, quests=1, map=1)
        == "/path?sheet=1&items=1&quests=1&map=1"
    )
    assert pack_url("/path") == "/path"


def test_has_inline_handler_onclick():
    """Detect onclick attribute."""
    el = MockElement({"onclick": "foo()", "id": "btn"})
    assert has_inline_handler(el) is True


def test_has_inline_handler_onsubmit():
    """Detect onsubmit attribute."""
    el = MockElement({"onsubmit": "return validate()", "class": "form"})
    assert has_inline_handler(el) is True


def test_has_inline_handler_other_on():
    """Detect other on* attributes."""
    for attr in ("onmousedown", "onmouseup", "onkeydown", "onkeyup", "onkeypress"):
        el = MockElement({attr: "handler()"})
        assert has_inline_handler(el) is True, f"failed for {attr}"


def test_has_inline_handler_none():
    """No on* attribute gives False."""
    el = MockElement({"id": "btn", "class": "btn", "data-print-sheet": "true"})
    assert has_inline_handler(el) is False


def test_has_inline_handler_empty_attr():
    """Empty on* attribute still counts."""
    el = MockElement({"onclick": "", "id": "btn"})
    assert has_inline_handler(el) is True


def test_split_known_no_known_bugs():
    """With no KNOWN_BUGS entries, all problems are new."""
    from scripts.flow_checks.flow_6_print import split_known

    new, known = split_known(["@1280: http 500 /x", "@1280: console error"])
    assert new == ["@1280: http 500 /x", "@1280: console error"]
    assert known == []


def test_expected_sections_defaults():
    """Default flags show sheet, items, quests; hide map."""
    flags = {"sheet": 1, "items": 1, "quests": 1, "map": 0}
    assert expected_sections(flags) == {"sheet": True, "items": True, "quests": True, "map": False}


def test_expected_sections_sheet_off():
    """sheet=0 hides the character sheet section."""
    flags = {"sheet": 0, "items": 1, "quests": 1, "map": 0}
    result = expected_sections(flags)
    assert result["sheet"] is False
    assert result["items"] is True
    assert result["quests"] is True
    assert result["map"] is False


def test_expected_sections_items_off():
    """items=0 hides item cards section."""
    flags = {"sheet": 1, "items": 0, "quests": 1, "map": 0}
    result = expected_sections(flags)
    assert result["sheet"] is True
    assert result["items"] is False
    assert result["quests"] is True
    assert result["map"] is False


def test_expected_sections_quests_off():
    """quests=0 hides ready quests section."""
    flags = {"sheet": 1, "items": 1, "quests": 0, "map": 0}
    result = expected_sections(flags)
    assert result["sheet"] is True
    assert result["items"] is True
    assert result["quests"] is False
    assert result["map"] is False


def test_expected_sections_map_on():
    """map=1 shows map section."""
    flags = {"sheet": 1, "items": 1, "quests": 1, "map": 1}
    result = expected_sections(flags)
    assert result["sheet"] is True
    assert result["items"] is True
    assert result["quests"] is True
    assert result["map"] is True


def test_expected_sections_all_off():
    """All flags off hides all sections."""
    flags = {"sheet": 0, "items": 0, "quests": 0, "map": 0}
    assert expected_sections(flags) == {
        "sheet": False,
        "items": False,
        "quests": False,
        "map": False,
    }


def test_expected_sections_defaults_when_missing():
    """Missing flags fall back to defaults (sheet/items/quests on, map off)."""
    flags = {}
    assert expected_sections(flags) == {"sheet": True, "items": True, "quests": True, "map": False}

    flags = {"sheet": 1}
    assert expected_sections(flags) == {"sheet": True, "items": True, "quests": True, "map": False}


def test_table_sheet_class_line_reads_text_before_level():
    line = "Fighter 2 / Wizard 1, Level 3. Printed 4 May 2026."
    assert table_sheet_class_line(line) == "Fighter 2 / Wizard 1"


def test_table_sheet_class_line_skips_player_and_handles_missing():
    assert table_sheet_class_line("Played by Sam. Rogue, Level 2. Printed 4 May 2026.") == "Rogue"
    assert table_sheet_class_line("") == ""


@pytest.mark.story("U986")
def test_coin_reader_ignores_full_unit_name():
    from scripts.flow_checks.flow_6_print import short_units

    for text in ("60 gpgold pieces", "60 gp\ngold pieces", "60 gp"):
        assert short_units(text) == "60 gp"


@pytest.mark.story("U823")
def test_sheet_tab_path():
    assert sheet_tab_path("/c/demo/characters/1/", "overview") == "/c/demo/characters/1/"
    assert sheet_tab_path("/c/demo/characters/1/", "inventory") == (
        "/c/demo/characters/1/?tab=inventory"
    )

import pytest

from core import formatting
from player_characters import sheet


@pytest.mark.story("U69")
def test_format_modifier():
    assert formatting.format_modifier(None) == "—"
    assert formatting.format_modifier(0) == "+0"
    assert formatting.format_modifier(3) == "+3"
    assert formatting.format_modifier(-1) == "−1"


@pytest.mark.story("U69")
def test_constants_and_sheet_reexport():
    assert formatting.MINUS == "−"
    assert formatting.DASH == "—"
    assert sheet.format_modifier is formatting.format_modifier
    assert sheet.DASH is formatting.DASH
    assert sheet.MINUS is formatting.MINUS

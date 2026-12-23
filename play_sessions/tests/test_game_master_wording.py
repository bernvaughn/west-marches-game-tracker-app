import re
from pathlib import Path

import pytest
from django.conf import settings

TEMPLATES = Path(settings.BASE_DIR) / "play_sessions" / "templates" / "play_sessions"

CASES = [
    ("_party_lineup.html", "The game master records who played"),
    ("_sheet_history.html", "after the game master takes attendance"),
    ("_who_is_coming.html", "Your game master can change this in Take attendance."),
    ("_rsvp_section.html", "Ask your game master if you need a change."),
]


@pytest.mark.story("U988")
@pytest.mark.parametrize(("name", "text"), CASES)
def test_player_text_spells_out_game_master(name, text):
    source = (TEMPLATES / name).read_text()
    assert text in source
    assert not re.search(r"\bGM\b", source)

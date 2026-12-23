import re
from pathlib import Path

import pytest
from django.urls import reverse

CSS = Path(__file__).resolve().parents[2] / "static/css/areas/choice_cards.css"


@pytest.mark.story("U936")
def test_deck_example_on_reference_page(client, login, site_admin):
    html = login(site_admin).get(reverse("site_design")).content.decode()
    assert len(re.findall(r'<li class="wm-choice-seg wm-choice-seg--', html)) == 18
    for state in ("done", "now", "aside", "todo"):
        assert f"wm-choice-seg--{state}" in html
    assert html.count("wm-choice-seg--now") == 2
    assert not re.search(r"wm-choice-seg[^>]*></li>", html)
    for text in ("3 of 9", "Pick 1 of 4", "Chosen (2)", "Decide later (1)", "Open this card"):
        assert text in html


@pytest.mark.story("U936")
def test_choice_cards_css_tokens_and_sections():
    css = CSS.read_text()
    assert not re.search(r"#[0-9a-fA-F]{3,6}\b", css)
    tail = [m for m in re.findall(r"/\* (Wide layout|Motion|Reduced motion) \*/", css)]
    assert tail == ["Wide layout", "Motion", "Reduced motion"]
    assert css.rstrip().endswith("/* Reduced motion */")

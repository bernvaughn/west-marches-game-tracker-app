import re
from pathlib import Path

import pytest
from django.urls import reverse

CSS = Path(__file__).resolve().parents[2] / "static/css/areas/choice_cards.css"


@pytest.mark.story("U936")
def test_deck_example_on_reference_page(client, login, site_admin):
    html = login(site_admin).get(reverse("site_design")).content.decode()
    assert len(re.findall(r'<li class="wm-choice-seg wm-choice-seg--', html)) == 27
    for state in ("done", "now", "aside", "todo"):
        assert f"wm-choice-seg--{state}" in html
    assert html.count("wm-choice-seg--now") == 3
    assert not re.search(r"wm-choice-seg[^>]*></li>", html)
    for text in ("3 of 9", "Pick 1 of 4", "Chosen (2)", "Decide later (1)", "Open this card"):
        assert text in html


@pytest.mark.story("U936")
def test_choice_cards_css_tokens_and_sections():
    css = CSS.read_text()
    assert not re.search(r"#[0-9a-fA-F]{3,6}\b", css)
    tail = [m for m in re.findall(r"/\* (Wide layout|Motion|Reduced motion) \*/", css)]
    assert tail == ["Wide layout", "Motion", "Reduced motion"]
    assert css.rstrip().rsplit("/* Reduced motion */", 1)[1].lstrip().startswith("@media")


@pytest.mark.story("U936")
def test_hand_and_stack_examples_on_reference_page(client, login, site_admin):
    from bs4 import BeautifulSoup

    html = login(site_admin).get(reverse("site_design")).content.decode()
    soup = BeautifulSoup(html, "html.parser")
    assert soup.find(id="component-option-card") and soup.find(id="component-option-stack")
    labels = soup.select("label.wm-option-card")
    assert labels
    for label in labels:
        assert label.find("input", type=["radio", "checkbox"])
        assert not label.find(attrs={"aria-pressed": True})
    assert soup.select("input[type=radio][value=defense][checked]")
    for text in (
        "Pick a card",
        "Search 21 weapons",
        "Simple, 11 weapons",
        "Martial, 10 weapons",
        "Tap a card to pick it.",
    ):
        assert text in html
    assert soup.select_one("button:disabled")
    assert soup.select('button.wm-option-stack[aria-expanded="true"]')
    assert soup.select_one('p.wm-choice-picked[aria-live="polite"]')


@pytest.mark.story("U936")
def test_option_card_css_rules():
    css = CSS.read_text()
    for rule in (":checked", ":focus-visible", "keep-all"):
        assert rule in css

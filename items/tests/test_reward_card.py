import pytest
from django.template.loader import render_to_string

from items.rarity import Rarity
from items.templatetags.reward_tags import reward_tier

GLOW = {"rare", "very_rare"}
BIG = {"legendary"}


class FakeItem:
    def __init__(self, name="Healing potion", symbol="🧪", rarity="rare"):
        self.name = name
        self.symbol = symbol
        self.rarity = rarity


def expected(value):
    return "glow" if value in GLOW else "big" if value in BIG else "plain"


@pytest.mark.story("U973")
@pytest.mark.parametrize("rarity", list(Rarity))
def test_reward_tier_for_every_rarity(rarity):
    assert reward_tier(rarity.value) == expected(rarity.value)


@pytest.mark.story("U973")
@pytest.mark.parametrize("value", ["", None, "mythic"])
def test_reward_tier_unknown_is_plain(value):
    assert reward_tier(value) == "plain"


@pytest.mark.story("U973")
def test_reward_tier_accepts_an_item():
    assert reward_tier(FakeItem(rarity="legendary")) == "big"


@pytest.mark.story("U973")
def test_card_shows_icon_name_quantity_and_tier():
    html = render_to_string("components/reward_card.html", {"item": FakeItem(), "qty": 3})
    assert "🧪" in html
    assert "Healing potion" in html
    assert "x3" in html
    assert 'data-wm-rarity="glow"' in html
    assert "data-wm-reveal-item" in html
    assert 'data-wm-announce="3 Healing potion"' in html


@pytest.mark.story("U973")
def test_card_hides_quantity_of_one_and_defaults_icon():
    html = render_to_string("components/reward_card.html", {"name": "Odd thing", "qty": 1})
    assert "x1" not in html
    assert "🎁" in html
    assert 'data-wm-rarity="plain"' in html
    assert 'data-wm-announce="1 Odd thing"' in html


@pytest.mark.story("U973")
def test_coins_card_is_not_a_reveal_item():
    html = render_to_string("components/reward_card.html", {"coins_cp": 1525})
    assert "data-wm-coins" in html
    assert "data-wm-reveal-item" not in html


@pytest.mark.story("U973")
def test_fanfare_assets_load_reward_css():
    html = render_to_string("player_characters/characters/_fanfare_assets.html")
    assert "css/reward_reveal.css" in html

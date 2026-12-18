"""The downtime result turns over like a card (CSS only)."""

from pathlib import Path

import pytest
from django.conf import settings
from django.urls import reverse

from downtime import services

pytestmark = [pytest.mark.django_db, pytest.mark.story("U682")]


class FirstEntryRng:
    def random(self):
        return 0.0


def _result_page(login, club, player, character, action, entries):
    entries[0].flavour = "Warm and golden."
    entries[0].save()
    services.award(character, 3)
    result = services.spend(character, action, None, FirstEntryRng())
    url = reverse("downtime:result", args=[club.slug, result.pk])
    return login(player).get(url).content.decode()


def test_result_page_has_reveal_card_then_gains(login, club, player, character, action, entries):
    html = _result_page(login, club, player, character, action, entries)
    card = html.index("data-reveal-card")
    gains = html.index("data-reveal-gains")
    assert card < html.index("Bread") < html.index("Warm and golden.") < gains
    assert gains < html.index("You earned:")


def test_result_body_has_no_inline_script_or_style(login, club, player, character, action, entries):
    html = _result_page(login, club, player, character, action, entries)
    body = html[html.index("data-reveal-card") : html.index("data-reveal-gains") + 600]
    assert "style=" not in body
    assert "<script" not in body


def test_css_turns_animation_off_for_reduced_motion():
    css = (Path(settings.BASE_DIR) / "static/css/areas/downtime.css").read_text()
    block = css[css.index("prefers-reduced-motion: reduce", css.index("wm-reveal-card")) :]
    assert ".wm-reveal-card" in block
    assert ".wm-reveal-gains" in block
    assert "animation: none" in block


def test_plain_spend_drops_balance_by_cost(login, club, player, character, action, entries):
    services.award(character, 2)
    client = login(player)
    response = client.post(reverse("downtime:spend", args=[club.slug, action.pk]), follow=True)
    assert (
        f"{character.name} now has <strong>{2 - action.cost}</strong>" in response.content.decode()
    )
    assert services.balance(character) == 2 - action.cost

"""Printed card and slip text is 8pt or larger (computed in print media)."""

import pytest
from django.urls import reverse

from items.models import Item
from ledger.services import Line, record
from play_tracker.tests import factories

pytestmark = [pytest.mark.browser, pytest.mark.story("U1040"), pytest.mark.django_db]

# 8pt computes to 10.6667px; allow a small rounding margin.
MIN_PX = 32 / 3 - 0.01

SIZES = """(rootSelector) => {
  const out = [];
  for (const root of document.querySelectorAll(rootSelector)) {
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    let node;
    while ((node = walker.nextNode())) {
      const text = node.textContent.trim();
      const el = node.parentElement;
      if (!text || !el) continue;
      if (el.closest('.visually-hidden') || el.closest('script, style')) continue;
      let hidden = false;
      for (let e = el; e && e !== root.parentElement; e = e.parentElement) {
        if (getComputedStyle(e).display === 'none') { hidden = true; break; }
      }
      if (hidden) continue;
      out.push({
        cls: el.className || el.tagName,
        text: text.slice(0, 40),
        px: parseFloat(getComputedStyle(el).fontSize),
      });
    }
  }
  return out;
}"""


def _sizes(live_server, session_id, url, selector):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page.route("**/todo-badges/**", lambda route: route.abort())
            assert page.goto(live_server.url + url).status == 200
            page.wait_for_load_state("networkidle")
            page.emulate_media(media="print")
            page.evaluate("document.fonts.ready")
            return page.evaluate(SIZES, selector)
        finally:
            browser.close()


def _assert_big_enough(rows):
    assert rows
    small = [r for r in rows if r["px"] < MIN_PX]
    assert not small, f"Text below 8pt: {small}"


def test_item_cards_print_at_8pt(live_server, login, club, player, character):
    rapier = Item.objects.create(
        club=club,
        name="Rapier",
        weapon_category="martial_melee",
        damage_dice="1d8",
        damage_type="piercing",
        weapon_properties="finesse",
        mastery="vex",
        rarity="rare",
        weight_hundredth_lb=200,
        description="A slender blade.",
    )
    armor = Item.objects.create(club=club, name="Leather Armor", armor_base_ac=11, armor_dex="full")
    record(character, "award", [Line(item=i, quantity=1) for i in (rapier, armor)])
    url = reverse("characters:print_items", args=[club.slug, character.pk])
    session_id = login(player).cookies["sessionid"].value
    _assert_big_enough(_sizes(live_server, session_id, url, ".wm-item-card"))


def test_loot_cards_print_at_8pt(live_server, login, club, game_master):
    item = Item.objects.create(
        club=club,
        name="Rapier",
        weapon_category="martial_melee",
        damage_dice="1d8",
        damage_type="piercing",
        value_cp=100,
    )
    url = reverse("items:loot_cards_print", args=[club.slug]) + f"?qty_{item.pk}=1"
    session_id = login(game_master).cookies["sessionid"].value
    _assert_big_enough(_sizes(live_server, session_id, url, ".wm-item-card"))


def test_slips_print_at_8pt(live_server, login, club, player, character):
    wiz = factories.wizard(club, character.owner)
    url = reverse("characters:slips_print", args=[club.slug]) + f"?characters={wiz.pk}"
    session_id = login(player).cookies["sessionid"].value
    _assert_big_enough(_sizes(live_server, session_id, url, ".wm-slip"))

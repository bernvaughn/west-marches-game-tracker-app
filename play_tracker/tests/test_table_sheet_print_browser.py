"""Check actual Chromium PDF pagination on both supported paper sizes."""

import re

import pytest
from django.urls import reverse

from play_tracker.tests import factories
from spells.models import CharacterSpell, Spell

pytestmark = [pytest.mark.browser, pytest.mark.story("U791")]


def _pages(page, paper):
    return len(re.findall(rb"/Type\s*/Page\b", page.pdf(format=paper)))


@pytest.mark.parametrize("kind", ["noncaster", "wizard", "overflow"])
def test_table_sheet_pdf(live_server, login, club, player, character, kind):
    from playwright.sync_api import sync_playwright

    hero = character if kind == "noncaster" else factories.wizard(club, character.owner)
    if kind == "wizard":
        spell = Spell.objects.create(club=club, name="Chosen spell", level=1)
        CharacterSpell.objects.create(
            character=hero, spell=spell, source_key=f"class-{hero.class_option_id}", list="spell"
        )
    if kind == "overflow":
        for i in range(40):
            factories.feature_with_uses(hero, "long", name=f"Technique {i:02d}")
            factories.potion(club, hero, name=f"Potion {i:02d}")
        for i in range(60):
            spell = Spell.objects.create(club=club, name=f"Prepared spell {i:02d}", level=1)
            CharacterSpell.objects.create(
                character=hero,
                spell=spell,
                source_key=f"class-{hero.class_option_id}",
                list="spell",
            )

    url = live_server.url + reverse("play_tracker:table_sheet", args=[club.slug, hero.pk])
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.context.add_cookies([{"name": "sessionid", "value": session_id, "url": url}])
            # The nav badge poll redirects a player to login and would leave the sheet.
            page.route("**/todo-badges/**", lambda route: route.abort())
            assert page.goto(url).status == 200
            page.wait_for_load_state("networkidle")
            page.emulate_media(media="print")
            page.evaluate("document.fonts.ready")
            parts = page.locator(".wm-ts-part")
            expected = {
                "noncaster": ["character", "inventory"],
                "wizard": ["character", "inventory", "spells"],
                "overflow": ["character", "features-more", "inventory", "spells"],
            }[kind]
            assert parts.count() == len(expected)
            assert page.get_by_role("heading", name="Notes", exact=True).is_visible()
            for paper in ("A4", "Letter"):
                total = _pages(page, paper)
                counts = []
                for name in expected:
                    selector = f".wm-ts-part--{name}"
                    parts.evaluate_all(
                        "(nodes, s) => nodes.forEach(node => node.hidden = !node.matches(s))",
                        selector,
                    )
                    counts.append(_pages(page, paper))
                assert counts[0] == 1
                assert total == sum(counts)
                if kind == "overflow":
                    assert counts[1] >= 1 and counts[2] >= 2 and counts[3] >= 2
                else:
                    assert counts == [1] * len(expected)
                parts.evaluate_all("nodes => nodes.forEach(node => node.hidden = false)")
            if kind == "overflow":
                text = page.inner_text("body")
                for i in range(40):
                    assert text.count(f"Technique {i:02d}") == 1
                    assert text.count(f"Potion {i:02d}") == 1
        finally:
            browser.close()


@pytest.mark.story("U1037")
def test_armed_caster_page_one_pdf(live_server, login, club, player, character):
    from playwright.sync_api import sync_playwright

    from items.models import Item
    from ledger.services import Line, record

    hero = factories.wizard(club, character.owner)
    for name, cat, props in (
        ("Dagger", "simple_melee", "1d4"),
        ("Longbow", "martial_ranged", "1d8"),
        ("Quarterstaff", "simple_melee", "1d6"),
    ):
        item = Item.objects.create(
            club=club, name=name, weapon_category=cat, damage_dice=props, damage_type="piercing"
        )
        record(hero, "award", [Line(item=item, quantity=1)])
    for i in range(12):
        factories.feature_with_uses(hero, "long", name=f"Technique {i:02d}")

    url = live_server.url + reverse("play_tracker:table_sheet", args=[club.slug, hero.pk])
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.context.add_cookies([{"name": "sessionid", "value": session_id, "url": url}])
            page.route("**/todo-badges/**", lambda route: route.abort())
            assert page.goto(url).status == 200
            page.wait_for_load_state("networkidle")
            page.emulate_media(media="print")
            page.evaluate("document.fonts.ready")
            assert page.locator(".wm-ts-attacks").is_visible()
            parts = page.locator(".wm-ts-part")
            for paper in ("A4", "Letter"):
                parts.evaluate_all(
                    "nodes => nodes.forEach(n => n.hidden = !n.matches('.wm-ts-part--character'))"
                )
                assert _pages(page, paper) == 1
                parts.evaluate_all("nodes => nodes.forEach(node => node.hidden = false)")
        finally:
            browser.close()


@pytest.mark.story("U1039")
@pytest.mark.parametrize("kind", ["demo", "crowded"])
def test_inventory_last_page_has_an_item(
    transactional_db, live_server, login, club, player, character, kind
):
    from django.core.management import call_command
    from playwright.sync_api import sync_playwright

    from player_characters.models import Character

    if kind == "demo":
        call_command("seed_demo", verbosity=0)
        hero = Character.objects.get(name="Borin Stonefist")
        user, club_slug = hero.owner.user, hero.club.slug
    else:
        for i in range(22):
            factories.potion(club, character, name=f"Potion {i:02d}")
        hero, user, club_slug = character, player, club.slug
    url = live_server.url + reverse("play_tracker:table_sheet", args=[club_slug, hero.pk])
    session_id = login(user).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.context.add_cookies([{"name": "sessionid", "value": session_id, "url": url}])
            page.route("**/todo-badges/**", lambda route: route.abort())
            assert page.goto(url).status == 200
            page.wait_for_load_state("networkidle")
            page.emulate_media(media="print")
            page.evaluate("document.fonts.ready")
            page.locator(".wm-ts-part").evaluate_all(
                "nodes => nodes.forEach(n => n.hidden = !n.matches('.wm-ts-part--inventory'))"
            )
            assert page.locator('tbody[aria-label="New items"] tr').count() >= 3
            for paper in ("Letter", "A4"):
                with_blank = _pages(page, paper)
                page.locator('tbody[aria-label="New items"]').evaluate("n => n.hidden = true")
                without_blank = _pages(page, paper)
                page.locator('tbody[aria-label="New items"]').evaluate("n => n.hidden = false")
                assert with_blank == without_blank, paper
        finally:
            browser.close()


@pytest.mark.story("U1039")
@pytest.mark.parametrize("features", [0, 7, 8])
def test_short_sheet_prints_two_pages(live_server, login, club, player, character, features):
    from playwright.sync_api import sync_playwright

    from play_tracker.printing import sheet_context
    from play_tracker.tracker import tracker_for

    hero = factories.wizard(club, character.owner)
    for i in range(features):
        factories.feature_with_uses(hero, "long", name=f"Technique {i:02d}")
    sheet = sheet_context(tracker_for(hero), None, character=hero)
    assert sheet["pages"] == 2
    assert not sheet["feature_groups_more"]

    url = live_server.url + reverse("play_tracker:table_sheet", args=[club.slug, hero.pk])
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.context.add_cookies([{"name": "sessionid", "value": session_id, "url": url}])
            page.route("**/todo-badges/**", lambda route: route.abort())
            assert page.goto(url).status == 200
            page.wait_for_load_state("networkidle")
            page.emulate_media(media="print")
            page.evaluate("document.fonts.ready")
            assert page.locator(".wm-ts-part--spells").count() == 0
            for paper in ("A4", "Letter"):
                assert _pages(page, paper) == sheet["pages"]
                parts = page.locator(".wm-ts-part")
                parts.evaluate_all(
                    "nodes => nodes.forEach(n => n.hidden = !n.matches('.wm-ts-part--character'))"
                )
                assert _pages(page, paper) == 1
                parts.evaluate_all("nodes => nodes.forEach(node => node.hidden = false)")
        finally:
            browser.close()

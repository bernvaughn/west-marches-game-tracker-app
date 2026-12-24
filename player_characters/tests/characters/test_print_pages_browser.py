"""Printed PDFs: no blank page in slips or the session pack, same text scale in the pack."""

import re
import zlib

import pytest
from django.urls import reverse

from items.models import Item
from ledger.services import Line, record
from play_tracker.tests import factories
from player_characters.models import Character

pytestmark = [pytest.mark.browser, pytest.mark.django_db]

PAPERS = ["Letter", "A4"]
SCALE = re.compile(rb"^([\d.]+) 0 0 \1 118\.75 118\.75 cm$", re.M)


def _pdf(live_server, session_id, url, paper):
    from playwright.sync_api import sync_playwright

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
            return page.pdf(format=paper)
        finally:
            browser.close()


def _pages(pdf):
    return len(re.findall(rb"/Type\s*/Page\b", pdf))


def _scales(pdf):
    found = set()
    for m in re.finditer(rb"stream\r?\n(.*?)endstream", pdf, re.S):
        try:
            content = zlib.decompress(m.group(1))
        except zlib.error:
            continue
        found.update(SCALE.findall(content))
    return found


@pytest.mark.story("U1042")
@pytest.mark.parametrize("paper", PAPERS)
@pytest.mark.parametrize("count,pages", [(12, 1), (13, 2), (15, 2)])
def test_slips_print_no_blank_page(live_server, login, club, player, paper, count, pages):
    owner = player.memberships.get(club=club)
    tall = factories.warlock(club, owner, level=11)
    tall.name = "Wren Thistledown"
    tall.species = "Half-Elf of the Silver Marches"
    tall.pronouns = "they/them"
    tall.save()
    chosen = [tall.pk]
    for i in range(count - 1):
        chosen.append(Character.objects.create(club=club, owner=owner, name=f"Hero {i}").pk)
    url = (
        live_server.url
        + reverse("characters:slips_print", args=[club.slug])
        + "?"
        + "&".join(f"characters={pk}" for pk in chosen)
    )
    pdf = _pdf(live_server, login(player).cookies["sessionid"].value, url, paper)
    assert _pages(pdf) == pages


@pytest.mark.story("U1043")
@pytest.mark.parametrize("paper", PAPERS)
def test_pack_cards_have_no_blank_page(live_server, login, club, player, character, paper):
    items = [Item.objects.create(club=club, name=f"Thing {i}", value_cp=10) for i in range(9)]
    record(character, "award", [Line(item=i, quantity=1) for i in items])
    url = (
        live_server.url
        + reverse("characters:print_session_pack", args=[club.slug, character.pk])
        + "?sheet=0&items=1&quests=0&map=0"
    )
    pdf = _pdf(live_server, login(player).cookies["sessionid"].value, url, paper)
    assert _pages(pdf) == 1


@pytest.mark.story("U1040")
@pytest.mark.parametrize("paper", PAPERS)
def test_table_sheet_text_scale_is_the_same_in_the_pack(
    live_server, login, club, player, character, paper
):
    items = [Item.objects.create(club=club, name=f"Thing {i}", value_cp=10) for i in range(9)]
    record(character, "award", [Line(item=i, quantity=1) for i in items])
    session_id = login(player).cookies["sessionid"].value
    alone = _pdf(
        live_server,
        session_id,
        live_server.url + reverse("play_tracker:table_sheet", args=[club.slug, character.pk]),
        paper,
    )
    pack = _pdf(
        live_server,
        session_id,
        live_server.url
        + reverse("characters:print_session_pack", args=[club.slug, character.pk])
        + "?sheet=1&items=1&quests=0&map=0",
        paper,
    )
    assert _scales(alone)
    assert _scales(pack) == _scales(alone)

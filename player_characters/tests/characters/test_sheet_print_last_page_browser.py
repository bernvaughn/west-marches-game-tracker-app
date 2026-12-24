"""The printed character sheet page never ends with a page that has no text."""

import re
import zlib

import pytest
from django.urls import reverse

from accounts.models import Membership
from spells.models import CharacterSpell, Spell
from spells.tests import factories

pytestmark = [pytest.mark.browser, pytest.mark.django_db, pytest.mark.story("U1044")]

PAPERS = ["A4", "Letter"]
OBJ = re.compile(rb"(\d+) 0 obj(.*?)endobj", re.S)


def _page_texts(pdf):
    """Return, per page in order, whether the page draws any text."""
    objs = {int(n): body for n, body in OBJ.findall(pdf)}

    def has_text(ref):
        body = objs[ref]
        data = re.search(rb"stream\r?\n(.*?)endstream", body, re.S).group(1)
        if b"FlateDecode" in body:
            data = zlib.decompress(data)
        return re.search(rb"T[jJ]\b", data) is not None

    pages = []
    root = next(b for b in objs.values() if re.search(rb"/Type\s*/Pages\b", b))
    for kid in re.findall(rb"(\d+) 0 R", re.search(rb"/Kids\s*\[(.*?)\]", root, re.S).group(1)):
        page = objs[int(kid)]
        refs = re.search(rb"/Contents\s*(\[.*?\]|\d+ 0 R)", page, re.S)
        ids = [int(r) for r in re.findall(rb"(\d+) 0 R", refs.group(1))] if refs else []
        pages.append(any(has_text(i) for i in ids))
    return pages


def _check(live_server, session_id, url, paper):
    """Grow a spacer at the top of the sheet until one more page prints. Check that page."""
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
            page.evaluate(
                "() => { const d = document.createElement('div'); d.id = 'wm-test-spacer';"
                " document.querySelector('.wm-sheet--page').prepend(d); }"
            )

            def pages(height):
                page.evaluate(
                    "h => { document.getElementById('wm-test-spacer').style.height = h + 'px'; }",
                    height,
                )
                return _page_texts(page.pdf(format=paper))

            first = pages(0)
            assert all(first), first
            low, high = 0, 1200  # 1200 px is more than one A4 or Letter page.
            while high - low > 1:
                mid = (low + high) // 2
                if len(pages(mid)) > len(first):
                    high = mid
                else:
                    low = mid
            grown = pages(high)
            assert len(grown) == len(first) + 1
            assert grown[-1], f"last page of {len(grown)} has no text at spacer {high}px"
        finally:
            browser.close()


def _url(live_server, character):
    return live_server.url + reverse("characters:detail", args=[character.club.slug, character.pk])


@pytest.mark.parametrize("paper", PAPERS)
def test_non_caster_sheet_ends_on_a_page_with_text(live_server, login, player, character, paper):
    session_id = login(player).cookies["sessionid"].value
    _check(live_server, session_id, _url(live_server, character), paper)


@pytest.mark.parametrize("paper", PAPERS)
def test_caster_sheet_with_spells_ends_on_a_page_with_text(live_server, login, club, player, paper):
    owner = Membership.objects.get(user=player, club=club)
    wizard = factories.wizard_class(club)
    character = factories.caster(club, owner, [(wizard, 5)])
    for name, level in [("Alarm", 1), ("Shield", 1), ("Web", 2)]:
        spell = Spell.objects.create(club=club, name=name, level=level, edition="2024")
        CharacterSpell.objects.create(
            character=character, spell=spell, source_key=f"class-{wizard.pk}", list="spell"
        )
    session_id = login(player).cookies["sessionid"].value
    _check(live_server, session_id, _url(live_server, character), paper)

"""Check the Choose spells page in setup on a phone and a desktop."""

import pytest
from django.urls import reverse

from accounts.models import Membership
from spells.models import Spell
from spells.tests import factories

pytestmark = [pytest.mark.story("U810"), pytest.mark.browser]


@pytest.mark.parametrize("width", [390, 1280])
def test_spells_setup_layout(width, transactional_db, live_server, club, player, login):
    from playwright.sync_api import expect, sync_playwright

    owner = Membership.objects.get(user=player, club=club)
    wizard = factories.wizard_class(club)
    character = factories.caster(club, owner, [(wizard, 3)], intelligence=16)
    character.setup_open = True
    character.save(update_fields=["setup_open"])
    for n in range(4):
        Spell.objects.create(club=club, name=f"Cantrip {n}", level=0, edition="2024").classes.add(
            wizard
        )
    path = reverse("spells:choose", args=[club.slug, character.pk])
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": width, "height": 844})
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            assert page.goto(live_server.url + path).ok
            page.evaluate("document.fonts.ready")
            expect(page.get_by_role("heading", level=1)).to_have_count(1)
            expect(page.locator('nav[aria-label="Setup progress"]')).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            if width == 390:
                assert page.locator("button.btn-primary").bounding_box()["height"] >= 44
        finally:
            browser.close()

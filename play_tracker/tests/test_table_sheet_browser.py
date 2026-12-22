"""Browser test: the table sheet prints on one page, on Letter and on A4."""

import re

import pytest
from django.test import Client
from django.urls import reverse

from accounts.models import Membership
from play_tracker.tests import factories

PAGE = re.compile(rb"/Type\s*/Page[^s]")


@pytest.mark.browser
@pytest.mark.story("U759")
@pytest.mark.parametrize("paper", ["Letter", "A4"])
def test_wizard_table_sheet_fits_one_page(transactional_db, live_server, club, player, paper):
    from playwright.sync_api import sync_playwright

    owner = Membership.objects.get(user=player, club=club)
    wizard = factories.wizard(club, owner)
    wizard.max_hp = 31
    wizard.save()
    factories.features_for_each_recharge(wizard)
    factories.potion(club, wizard)
    client = Client()
    client.force_login(player)
    session_id = client.cookies["sessionid"].value
    url = reverse("play_tracker:table_sheet", args=[club.slug, wizard.pk])
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context()
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            page.goto(live_server.url + url)
            page.wait_for_load_state("networkidle")
            page.emulate_media(media="print")
            parts = page.locator(".wm-ts-part").count()
            pdf = page.pdf(format=paper)
            # The sheet prints in parts on purpose. Each part must fit one page alone.
            part_pages = []
            for i in range(parts):
                page.evaluate(
                    """(keep) => document.querySelectorAll(".wm-ts-part").forEach(
                        (el, i) => { el.style.display = i === keep ? "" : "none"; })""",
                    i,
                )
                part_pages.append(len(PAGE.findall(page.pdf(format=paper))))
        finally:
            browser.close()
    assert parts >= 1
    assert part_pages == [1] * parts
    assert len(PAGE.findall(pdf)) == parts

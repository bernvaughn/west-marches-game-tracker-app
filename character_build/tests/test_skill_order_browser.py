import re

import pytest
from django.urls import reverse
from playwright.sync_api import expect, sync_playwright

from character_build.models import ProficiencyMark


def _open(pw, client, url, width):
    browser = pw.chromium.launch()
    page = browser.new_page(viewport={"width": width, "height": 900})
    page.context.add_cookies(
        [{"name": "sessionid", "value": client.cookies["sessionid"].value, "url": url}]
    )
    page.route("**/todo-badges/**", lambda route: route.abort())
    page.goto(url + "?tab=abilities")
    return browser, page


@pytest.mark.browser
@pytest.mark.django_db(transaction=True)
@pytest.mark.story("U1559")
def test_phone_skills_trained_first_and_sort_chips(live_server, login, player, club, character):
    for key in ("athletics", "stealth", "arcana", "history"):
        ProficiencyMark.objects.create(character=character, kind="skill", key=key)
    client = login(player)
    url = live_server.url + reverse("characters:detail", args=[club.slug, character.pk])
    with sync_playwright() as pw:
        browser, page = _open(pw, client, url, 375)
        phone = page.locator(".wm-skills-phone")
        expect(phone.locator("[data-wm-skill-list] .wm-skill-row")).to_have_count(4)
        more = phone.get_by_role("button", name="14 more skills")
        expect(more).to_have_attribute("aria-expanded", "false")
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        more.click()
        expect(more).to_have_attribute("aria-expanded", "true")
        expect(phone.locator("[data-wm-skill-rest]")).to_be_visible()

        trained = phone.get_by_role("radio", name="Trained first")
        trained.focus()
        page.keyboard.press("ArrowRight")
        alpha = phone.get_by_role("radio", name="A to Z")
        expect(alpha).to_be_checked()
        expect(phone.locator("[data-wm-skill-list] .wm-skill-row")).to_have_count(18)
        first = phone.locator("[data-wm-skill-list] .wm-skill-row").first
        assert "Acrobatics" in first.inner_text()
        page.reload()
        expect(page.locator(".wm-skills-phone").get_by_role("radio", name="A to Z")).to_be_checked()

        mod = page.locator(".wm-sheet-ability-mod").first
        score = page.locator(".wm-sheet-ability-scoreline").first
        size = "(el) => parseFloat(getComputedStyle(el).fontSize)"
        assert mod.evaluate(size) > score.evaluate(size)
        cells = page.locator(".wm-save-cell")
        cells.evaluate_all(
            "(els) => els.forEach((e) => e.style.setProperty('overflow-wrap', 'normal'))"
        )
        expect(cells).to_have_count(6)
        for i in range(6):
            assert cells.nth(i).evaluate("(el) => el.scrollWidth <= el.clientWidth")
        expect(cells.nth(2)).to_contain_text("CON")
        browser.close()


@pytest.mark.browser
@pytest.mark.django_db(transaction=True)
@pytest.mark.story("U1559")
def test_desktop_columns_and_print_show_everything(live_server, login, player, club, character):
    client = login(player)
    url = live_server.url + reverse("characters:detail", args=[club.slug, character.pk])
    with sync_playwright() as pw:
        browser, page = _open(pw, client, url, 1280)
        expect(page.locator(".wm-skills-phone")).to_be_hidden()
        expect(page.locator(".wm-skills-by-ability .wm-skill-row")).to_have_count(18)
        mod = page.locator(".wm-sheet-ability-mod").first
        score = page.locator(".wm-sheet-ability-scoreline").first
        size = "(el) => parseFloat(getComputedStyle(el).fontSize)"
        assert mod.evaluate(size) > score.evaluate(size)
        page.emulate_media(media="print")
        expect(page.locator(".wm-save-cell")).to_have_count(6)
        expect(page.locator(".wm-skills-by-ability .wm-skill-row")).to_have_count(18)
        expect(page.locator(".wm-skills-by-ability .wm-skill-row").first).to_be_visible()
        browser.close()


@pytest.mark.browser
@pytest.mark.django_db(transaction=True)
@pytest.mark.story("U1761")
@pytest.mark.parametrize("width", [320, 375, 414])
def test_phone_passive_line_in_skills_box_and_save_source_in_note(live_server, login, width):
    from django.core.management import call_command

    from player_characters.models import Character

    call_command("seed_demo")
    tilda = Character.objects.get(name="Tilda Brightwater")
    client = login(tilda.owner.user)
    url = live_server.url + reverse("characters:detail", args=[tilda.club.slug, tilda.pk])
    with sync_playwright() as pw:
        browser, page = _open(pw, client, url, width)
        page.wait_for_selector(".wm-save-cell .wm-explain", state="attached")
        expect(page.locator(".wm-build-skills .wm-passive-line")).to_be_visible()
        cell = page.locator(".wm-save-cell").filter(has=page.locator(".wm-explain")).first
        expect(cell.locator(".wm-build-src")).to_be_hidden()
        button = cell.locator(".wm-explain")
        expect(button).to_have_attribute("aria-label", re.compile(r"Where does the .* come from\?"))
        button.click()
        expect(cell.locator(".wm-explain-bubble")).to_contain_text("Proficient from")
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        browser.close()

import pytest
from django.urls import reverse

from player_characters import setup

pytestmark = pytest.mark.story("U2409")


def url(character, page):
    return reverse(f"characters:{page}", args=[character.club.slug, character.pk])


@pytest.mark.parametrize("page", ["edit", "setup_about"])
def test_add_change_clear(login, player, other_player, character, page):
    owner = login(player)
    reader = login(other_player)
    character.description = "Private history"
    character.save()
    sheet = url(character, "detail")
    form = url(character, page)
    assert 'name="physical_description"' in owner.get(form).content.decode()
    assert "Add height, weight or a description" in owner.get(sheet).content.decode()
    assert "physical_description" not in reader.get(sheet).content.decode()
    for text in ("Blue eyes", "A <cloak> & **boots**", ""):
        response = owner.post(
            form,
            {
                "name": character.name,
                "physical_description": text,
                "description": character.description,
            },
        )
        assert response.status_code == 302
        character.refresh_from_db()
        assert character.physical_description == text
        assert character.description == "Private history"
        html = reader.get(sheet).content.decode()
        assert "Private history" not in html
        assert "Add height, weight or a description" not in html
        if text == "Blue eyes":
            assert "Blue eyes" in html
            assert "data-wm-show-more hidden" in html
        elif text:
            assert "A &lt;cloak&gt; &amp; **boots**" in html
        else:
            assert "sheet-physical-description" not in html


@pytest.mark.parametrize("page", ["edit", "setup_about"])
def test_edit_permission_and_limit(login, player, other_player, character, page):
    form = url(character, page)
    data = {"name": character.name, "physical_description": "Tall"}
    assert login(other_player).post(form, data).status_code == 403
    character.refresh_from_db()
    assert character.physical_description == ""
    data["physical_description"] = "x" * 4001
    response = login(player).post(form, data)
    assert "physical_description" in response.context["form"].errors
    character.refresh_from_db()
    assert character.physical_description == ""


def test_about_with_only_physical_description(login, player, character):
    character.setup_open = True
    character.save()
    client = login(player)
    text = "Red hair.\n" * 399 + "Blue cloak"
    response = client.post(
        url(character, "setup_about"), {"physical_description": text.replace("\n", "\r\n")}
    )
    assert response.status_code == 302
    character.refresh_from_db()
    assert character.physical_description == text
    assert not next(step for step in setup.steps(character) if step.key == "about").done
    html = client.get(url(character, "detail")).content.decode()
    assert text in html
    assert 'aria-controls="sheet-physical-text"' in html
    assert (
        client.post(url(character, "setup_about"), {"physical_description": ""}).status_code == 302
    )


@pytest.mark.browser
@pytest.mark.parametrize("width", [375, 1280])
def test_description_controls(width, transactional_db, live_server, login, player, character):
    from playwright.sync_api import expect, sync_playwright

    session = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": width, "height": 844})
            context.add_cookies([{"name": "sessionid", "value": session, "url": live_server.url}])
            page = context.new_page()
            for route in ("setup_about", "edit"):
                page.goto(live_server.url + url(character, route))
                field = page.get_by_role("textbox", name="Physical description")
                field.fill("x" * 3599)
                count = page.get_by_text("3,600 of 4,000 characters")
                expect(count).to_have_count(0)
                field.press("x")
                expect(count).to_be_visible()
                field.press("Backspace")
                expect(count).to_be_hidden()
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            field.fill("Blue eyes")
            page.get_by_role("button", name="Save", exact=True).click()
            expect(page.locator("#sheet-physical-text")).to_have_text("Blue eyes")
            expect(page.locator("[data-wm-show-more]")).to_be_hidden()
            page.goto(live_server.url + url(character, "setup_about"))
            field.fill("A long red scarf.\n" * 12 + "x" * 500)
            page.get_by_role("button", name="Save", exact=True).click()
            text = page.locator("#sheet-physical-text")
            button = page.get_by_role("button", name="Show more")
            expect(button).to_be_visible()
            assert text.evaluate("e => e.scrollHeight > e.clientHeight")
            button.focus()
            page.keyboard.press("Enter")
            collapse = page.get_by_role("button", name="Show less")
            expect(collapse).to_have_attribute("aria-expanded", "true")
            assert text.evaluate("e => e.scrollHeight <= e.clientHeight")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.keyboard.press("Space")
            expect(button).to_have_attribute("aria-expanded", "false")
            page.emulate_media(media="print")
            expect(text).to_be_hidden()
        finally:
            browser.close()

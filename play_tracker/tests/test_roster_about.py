"""Character notes on the session roster and the guest GM access boundary."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from play_sessions.models import (
    PlayerRSVP,
    PlaySession,
    SessionAttendance,
    SessionTable,
    SessionWrapup,
)
from player_characters.models import Character

pytestmark = pytest.mark.django_db

PRIVATE = {
    "personality_traits": "Hums sea shanties",
    "ideals": "Justice for sailors",
    "bonds": "My lost crew",
    "flaws": "Fears the tide",
}


@pytest.fixture
def session(club):
    return PlaySession.objects.create(club=club, title="Night", starts_at=timezone.now())


@pytest.fixture
def hero(character, session):
    character.physical_description = "Red hair <brave>\nSilver boots"
    character.height_in = 62
    character.weight_lb = 140
    for field, value in PRIVATE.items():
        setattr(character, field, value)
    character.save()
    PlayerRSVP.objects.create(session=session, member=character.owner, answer=PlayerRSVP.Answer.YES)
    return character


def _url(club, session, name="roster"):
    return reverse(f"play_tracker:{name}", args=[club.slug, session.pk])


@pytest.mark.story("U242901")
@pytest.mark.parametrize("role", ["game_master", "club_admin"])
def test_prep_before_seating(request, login, role, club, session, hero):
    client = login(request.getfixturevalue(role))
    response = client.get(_url(club, session))
    html = response.content.decode()
    assert f'aria-controls="about-c{hero.pk}"' in html
    assert html.count('class="wm-roster-about"') == 1
    assert "5 ft 2 in · 140 lb" in html
    assert "Red hair &lt;brave&gt;<br>Silver boots" in html
    assert all(value in html for value in PRIVATE.values())
    assert 'id="roster-print-notes"' in html
    fragment = client.post(
        _url(club, session, "roster_save"),
        {"field": "initiative", "key": f"c{hero.pk}", "value": "11"},
        HTTP_X_REQUESTED_WITH="fetch",
    )
    assert f'aria-controls="about-c{hero.pk}"' in fragment.content.decode()
    assert b"Silver boots" not in fragment.content


@pytest.mark.story("U242901")
def test_blank_fields_and_empty_folds(login, game_master, club, session, character):
    url = _url(club, session)
    client = login(game_master)
    params = {"characters": character.pk}
    html = client.get(url, params).content.decode()
    assert "data-wm-roster-about" not in html
    assert "roster-print-notes" not in html
    character.ideals = "<b>truth</b>\n& justice"
    character.save()
    html = client.get(url, params).content.decode()
    assert "&lt;b&gt;truth&lt;/b&gt;<br>&amp; justice" in html
    assert "<dt>Flaws" not in html
    assert "wm-roster-about-line" not in html


@pytest.mark.story("U242902")
def test_guest_own_table_only(login, club, session, hero, other_player, game_master):
    own = SessionTable.objects.create(session=session, gm=other_player, gm_is_guest=True)
    other = SessionTable.objects.create(session=session, gm=game_master)
    client = login(other_player)
    url = _url(club, session)
    detail = reverse("play_sessions:session_detail", args=[club.slug, session.pk])
    page = client.get(detail).content.decode()
    assert url in page and "Print table sheets" not in page
    empty = client.get(url)
    assert empty.status_code == 200
    assert "Silver boots" not in empty.content.decode()
    assert login(hero.owner.user).get(url).status_code == 403
    SessionAttendance.objects.create(session=session, character=hero, played=True, table=own)
    outsider = Character.objects.create(club=club, owner=hero.owner, name="Elsewhere")
    SessionAttendance.objects.create(session=session, character=outsider, played=True, table=other)
    html = client.get(url, {"characters": outsider.pk}).content.decode()
    assert "Silver boots" in html and "5 ft 2 in · 140 lb" in html
    assert all(value not in html for value in PRIVATE.values())
    assert "Elsewhere" not in html and "Whole session" not in html
    assert not client.get(url).context["table_choices"]
    Character.objects.filter(pk=hero.pk).update(
        height_in=None, weight_lb=None, physical_description=""
    )
    private_only = client.get(url).content.decode()
    assert hero.name in private_only and "data-wm-roster-about" not in private_only
    assert all(value not in private_only for value in PRIVATE.values())
    hero.save()
    assert client.get(reverse("play_tracker:roster_paper", args=[club.slug])).status_code == 403
    save = _url(club, session, "roster_save")
    clear = _url(club, session, "roster_clear")
    data = {"key": f"c{hero.pk}", "field": "initiative", "value": "9"}
    for pk in (0, other.pk):
        query = f"?table={pk}"
        assert client.get(url + query).status_code == 404
        assert client.post(save + query, data).status_code == 404
        assert client.post(clear + query).status_code == 404
    headers = {"HTTP_X_REQUESTED_WITH": "fetch"}
    fragment = client.post(save + f"?table={own.pk}", data, **headers)
    assert fragment.status_code == 200
    assert all(value not in fragment.content.decode() for value in PRIVATE.values())
    data["key"] = f"c{outsider.pk}"
    assert client.post(save + f"?characters={outsider.pk}", data, **headers).status_code == 400
    assert client.post(clear).status_code == 302
    SessionWrapup.objects.create(session=session, table=own, created_by=game_master)
    assert client.get(url).status_code == 403
    assert client.post(save, data).status_code == 403
    assert client.post(clear).status_code == 403


@pytest.mark.story("U242901")
def test_roster_queries_stay_flat(login, game_master, club, session, hero):
    client = login(game_master)
    url = _url(club, session)

    def count(ids):
        with CaptureQueriesContext(connection) as queries:
            response = client.get(url, {"characters": ids})
        assert response.content.count(b"data-wm-roster-about hidden") == len(ids)
        return len(queries)

    count([hero.pk])
    one = count([hero.pk])
    ids = [hero.pk]
    for i in range(3):
        extra = Character.objects.create(club=club, owner=hero.owner, name=f"Extra {i}", **PRIVATE)
        ids.append(extra.pk)
    assert count(ids) == one


@pytest.mark.browser
@pytest.mark.story("U242901")
def test_folds_follow_character_through_sort_save_and_print(
    live_server, transactional_db, club, game_master, session, hero, login
):
    from playwright.sync_api import expect, sync_playwright

    url = live_server.url + _url(club, session)
    client = login(game_master)
    Character.objects.create(
        club=club, owner=hero.owner, name="Bram", physical_description="Gray eyes"
    )
    hero.physical_description = "Blue cape " * 50 + "\nSilver boots"
    hero.save()
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 375, "height": 850})
            page.context.add_cookies(
                [{"name": "sessionid", "value": client.cookies["sessionid"].value, "url": url}]
            )
            page.goto(url)
            button = page.get_by_role("button", name=f"About {hero.name}")
            notes = page.locator(f"#about-c{hero.pk}")
            preview = page.locator(f"#row-c{hero.pk} .wm-roster-about-line")
            expect(button).to_have_attribute("aria-expanded", "false")
            expect(notes).to_be_hidden()
            expect(preview).to_be_visible()
            assert page.locator(".wm-roster-page").evaluate("e => e.scrollWidth <= e.clientWidth")
            assert preview.evaluate("e => e.scrollWidth > e.clientWidth && e.clientWidth > 0")
            button.press("Enter")
            expect(button).to_have_attribute("aria-expanded", "true")
            expect(notes).to_be_visible()
            expect(preview).to_be_hidden()
            for width in (375, 768, 1280):
                page.set_viewport_size({"width": width, "height": 850})
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
                assert page.locator(".wm-roster-page").evaluate(
                    "e => e.scrollWidth <= e.clientWidth"
                )
            page.get_by_role("button", name="Open all").click()
            expect(page.locator(".wm-roster-about:visible")).to_have_count(2)
            page.get_by_role("link", name="Sort by initiative").click()
            roll = page.get_by_label("Initiative roll, Bram")
            roll.fill("19")
            roll.press("Tab")
            expect(page.locator(".wm-roster tbody tr").first).to_have_attribute("data-name", "Bram")
            expect(page.locator("tr[data-name=Bram] + .wm-roster-about")).to_contain_text(
                "Gray eyes"
            )
            expect(page.get_by_role("button", name="About Bram")).to_have_attribute(
                "aria-expanded", "true"
            )
            checkbox = page.get_by_label("Include character notes")
            expect(checkbox).not_to_be_checked()
            page.emulate_media(media="print")
            expect(notes).to_be_hidden()
            expect(preview).to_be_hidden()
            page.emulate_media(media="screen")
            page.get_by_role("button", name="Close all").click()
            expect(page.locator(".wm-roster-about:visible")).to_have_count(0)
            checkbox.check()
            page.emulate_media(media="print")
            expect(page.locator(".wm-roster-about:visible")).to_have_count(2)
            expect(notes).to_contain_text("Silver boots")
        finally:
            browser.close()

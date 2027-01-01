"""The class pill on a printed slip stays inside its part of the slip (Letter, print media)."""

import pytest
from django.urls import reverse

from accounts.models import Membership
from character_options.models import CharacterClass
from player_characters.models import Character, CharacterAddedClass
from player_characters.tests.test_class_subclass_pages import pick

pytestmark = [pytest.mark.browser, pytest.mark.story("U2493")]

MEASURE = """() => [...document.querySelectorAll('.wm-slip')].map(s => {
  const box = e => { const r = e.getBoundingClientRect();
    return {top: r.top, bottom: r.bottom, left: r.left, right: r.right}; };
  const pills = [...s.querySelectorAll('.wm-pill')];
  const cls = pills.find(p => p.querySelector('.wm-pill-label').textContent === 'Class');
  return {
    name: s.querySelector('h2').textContent,
    slip: box(s),
    cut: box(s.querySelector('.wm-pass-divider')),
    foot: box(s.querySelector('.wm-slip-foot')),
    pills: pills.map(box),
    cls: cls.querySelector('.wm-pill-value').textContent,
  };
})"""


def _make(club, player, name, cls_name, added=None):
    owner = Membership.objects.get(user=player, club=club)
    klass, _ = CharacterClass.objects.get_or_create(club=club, name=cls_name)
    c = Character.objects.create(
        club=club,
        owner=owner,
        name=name,
        class_option=klass,
        char_class=cls_name,
        level=10 if added else 3,
    )
    return c, klass


def test_slip_class_pill_fits(live_server, login, club, player):
    from playwright.sync_api import sync_playwright

    plain, _ = _make(club, player, "Fig", "Fighter")
    barb, bk = _make(club, player, "Bo Thistledown of the Silver Marches", "Barbarian")
    pick(barb, bk, "Path of the World Tree")
    multi, rk = _make(club, player, "Rin", "Rogue", added=True)
    fk = CharacterClass.objects.get(club=club, name="Fighter")
    CharacterAddedClass.objects.create(character=multi, character_class=fk, levels=4, position=1)
    pick(multi, rk, "Arcane Trickster")
    pick(multi, fk, "Eldritch Knight")
    ids = [plain.pk, barb.pk, multi.pk]
    url = (
        live_server.url
        + reverse("characters:slips_print", args=[club.slug])
        + "?"
        + "&".join(f"characters={i}" for i in ids)
    )
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 816, "height": 1056})
            page.context.add_cookies([{"name": "sessionid", "value": session_id, "url": url}])
            page.route("**/todo-badges/**", lambda route: route.abort())
            assert page.goto(url).status == 200
            page.wait_for_load_state("networkidle")
            page.emulate_media(media="print")
            page.evaluate("document.fonts.ready")
            page.wait_for_timeout(300)
            slips = page.evaluate(MEASURE)
        finally:
            browser.close()
    assert len(slips) == 3
    by_name = {s["name"]: s for s in slips}
    assert len(by_name) == 3
    for s in slips:
        assert abs((s["slip"]["bottom"] - s["slip"]["top"]) - 168) < 1.5
        for p in s["pills"]:
            assert p["right"] <= s["cut"]["left"] + 0.5
            assert p["left"] >= s["slip"]["left"]
            assert not (p["bottom"] > s["foot"]["top"] + 0.5 and p["top"] < s["foot"]["bottom"])
    assert by_name["Fig"]["cls"] == "Fighter"
    assert by_name["Bo Thistledown of the Silver Marches"]["cls"] in (
        "Barbarian",
        "Barbarian (Path of the World Tree)",
    )
    assert by_name["Rin"]["cls"] == "Rogue 6 / Fighter 4"

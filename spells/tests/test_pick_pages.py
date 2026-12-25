"""Tests of the Choose spells page, the remove URL and the history page."""

from datetime import timedelta

import pytest
from bs4 import BeautifulSoup
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from spells.models import CharacterSpell, CharacterSpellChange, Spell
from spells.tests import factories

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner(club, player):
    return Membership.objects.get(user=player, club=club)


@pytest.fixture
def setup(club, owner):
    cls = factories.wizard_class(club)
    character = factories.caster(club, owner, [(cls, 3)], intelligence=16)
    key = f"class-{cls.pk}"
    bolt = factories.fire_bolt(club)
    bolt.classes.add(cls)
    spell = Spell.objects.create(club=club, name="Shield", level=1, edition="2024")
    spell.classes.add(cls)
    fireball = factories.fireball(club)
    fireball.classes.add(cls)
    return character, key, bolt, spell, fireball


def _url(club, character, name="choose", *extra):
    return reverse(f"spells:{name}", args=[club.slug, character.pk, *extra])


@pytest.mark.story("U755")
def test_preview_then_confirm(club, setup, player, login):
    character, key, bolt, spell, fireball = setup
    client = login(player)
    html = client.get(_url(club, character)).content.decode()
    assert "Fireball" not in html and "Fire Bolt" in html
    assert "<script" not in str(BeautifulSoup(html, "html.parser").find("main"))
    data = {f"pick-{key}-cantrip": [str(bolt.pk)], "action": "preview"}
    response = client.post(_url(club, character), data)
    body = response.content.decode()
    assert response.status_code == 200
    assert "Cantrips 0 of 3" in body and "→ 1 of 3" in body or "&rarr; 1 of 3" in body
    assert "+5 to hit" in body
    assert not CharacterSpell.objects.exists() and not CharacterSpellChange.objects.exists()
    data["action"] = "confirm"
    response = client.post(_url(club, character), data)
    assert response.status_code == 302
    assert CharacterSpell.objects.filter(spell=bolt, source_key=key).count() == 1
    assert CharacterSpellChange.objects.filter(action="added").count() == 1


@pytest.mark.story("U755")
def test_too_many_is_refused_and_a_stranger_cannot_choose(club, setup, player, other_player, login):
    character, key, bolt, spell, fireball = setup
    for n in range(3):
        Spell.objects.create(club=club, name=f"X{n}", level=0, edition="2024")
    ids = [str(s.pk) for s in Spell.objects.filter(level=0)]
    response = login(player).post(
        _url(club, character), {f"pick-{key}-cantrip": ids, "action": "confirm"}
    )
    assert response.status_code == 400 or response.status_code == 200
    assert not CharacterSpell.objects.exists()
    other = login(other_player).post(
        _url(club, character), {f"pick-{key}-cantrip": [str(bolt.pk)], "action": "confirm"}
    )
    assert other.status_code in (403, 404)
    assert not CharacterSpell.objects.exists()


def _primary_buttons(response):
    soup = BeautifulSoup(response.content, "html.parser")
    return soup.find("main").find_all("button", class_="btn-primary")


@pytest.mark.story("U755")
def test_preview_over_the_limit_warns_and_hides_confirm(club, setup, player, login):
    character, key, bolt, *_ = setup
    for n in range(3):
        Spell.objects.create(club=club, name=f"X{n}", level=0, edition="2024")
    ids = [str(s.pk) for s in Spell.objects.filter(level=0)]
    assert len(ids) == 4
    response = login(player).post(
        _url(club, character), {f"pick-{key}-cantrip": ids, "action": "preview"}
    )
    body = response.content.decode()
    assert response.status_code == 200
    assert "alert-danger" in body
    assert "Wizard can have 3 cantrips. You ticked 4. Untick 1." in body
    assert 'value="confirm"' not in body
    soup = BeautifulSoup(response.content, "html.parser")
    boxes = soup.find_all("input", attrs={"name": f"pick-{key}-cantrip"})
    assert [b for b in boxes if b.has_attr("checked")] and len(
        [b for b in boxes if b.has_attr("checked")]
    ) == 4
    buttons = _primary_buttons(response)
    assert [b["value"] for b in buttons] == ["preview"]
    assert not CharacterSpell.objects.exists()


@pytest.mark.story("U755")
def test_preview_within_the_limit_has_one_primary_button(club, setup, player, login):
    character, key, bolt, *_ = setup
    response = login(player).post(
        _url(club, character), {f"pick-{key}-cantrip": [str(bolt.pk)], "action": "preview"}
    )
    assert "alert-danger" not in response.content.decode()
    assert [b.get_text(strip=True) for b in _primary_buttons(response)] == ["Confirm"]


@pytest.mark.story("U755")
def test_a_dead_character_cannot_choose(club, setup, player, login):
    character, key, bolt, *_ = setup
    character.died_on = timezone.localdate()
    character.save()
    client = login(player)
    assert client.get(_url(club, character)).status_code == 200
    response = client.post(
        _url(club, character), {f"pick-{key}-cantrip": [str(bolt.pk)], "action": "confirm"}
    )
    assert response.status_code == 403


@pytest.mark.story("U756")
def test_undo_by_the_owner_and_remove_by_a_gm_with_history(
    club, setup, player, game_master, login, monkeypatch
):
    character, key, bolt, *_ = setup
    client = login(player)
    client.post(_url(club, character), {f"pick-{key}-cantrip": [str(bolt.pk)], "action": "confirm"})
    pick = CharacterSpell.objects.get()
    remove = _url(club, character, "remove", pick.pk)
    assert "Undo" in client.get(_url(club, character)).content.decode()
    later = timezone.now() + timedelta(hours=25)
    monkeypatch.setattr(timezone, "now", lambda: later)
    assert client.post(remove).status_code == 403
    gm = login(game_master)
    gm.post(remove, {"note": ""})
    assert CharacterSpell.objects.exists()
    gm.post(remove, {"note": "Wrong list"})
    assert not CharacterSpell.objects.exists()
    html = gm.get(_url(club, character, "history")).content.decode()
    assert "Added" in html and "Removed" in html and "Wrong list" in html and "Fire Bolt" in html


@pytest.mark.story("U756")
def test_the_owner_undo_works_inside_24_hours(club, setup, player, login):
    character, key, bolt, *_ = setup
    client = login(player)
    client.post(_url(club, character), {f"pick-{key}-cantrip": [str(bolt.pk)], "action": "confirm"})
    pick = CharacterSpell.objects.get()
    assert client.post(_url(club, character, "remove", pick.pk)).status_code == 302
    assert not CharacterSpell.objects.exists()


@pytest.mark.story("U873")
def test_the_page_shows_numbers_cards_filters_and_a_tally(club, setup, player, login):
    character, key, bolt, spell, fireball = setup
    client = login(player)
    soup = BeautifulSoup(client.get(_url(club, character)).content.decode(), "html.parser")
    stats = soup.select_one("dl.wm-spell-stats").get_text(" ", strip=True)
    assert "Spell list" in stats and "Spell attack +5" in stats and "Save DC 13" in stats
    cards = soup.select("li[data-spell-card]")
    assert {c["data-name"] for c in cards} == {"fire bolt", "shield"}
    assert all(c.has_attr("data-level") and c.has_attr("data-school") for c in cards)
    levels = [g.select_one("li")["data-level"] for g in soup.select("[data-spell-group]")]
    assert levels == sorted(levels)
    assert soup.select_one("[data-spell-filters]").has_attr("hidden")
    options = [o["value"] for o in soup.select("#spell-level option") if o["value"]]
    assert options == ["0", "1"]
    tally = soup.select_one(f'[data-tally-field="pick-{key}-cantrip"]')
    assert "0 of 3" in tally.get_text(" ", strip=True)
    assert tally["data-saved"] == "0" and tally["data-limit"] == "3"
    assert len(soup.select('button[name="action"]')) == 1
    assert len(soup.select("button.btn-primary")) == 1


@pytest.mark.story("U873")
def test_the_tally_counts_a_ticked_box_after_a_failed_preview(club, setup, player, login):
    character, key, bolt, spell, fireball = setup
    name = f"pick-{key}-cantrip"
    data = {name: [str(bolt.pk), "999999"], "action": "preview"}
    response = login(player).post(_url(club, character), data)
    soup = BeautifulSoup(response.content.decode(), "html.parser")
    tally = soup.select_one(f'[data-tally-field="{name}"]')
    assert tally is not None
    assert "1 new" in tally.get_text(" ", strip=True)
    assert "1 of 3" in tally.get_text(" ", strip=True)


@pytest.mark.story("U1107")
def test_wizard_page_says_spellbook_is_not_tracked(club, setup, player, login):
    character = setup[0]
    html = login(player).get(_url(club, character)).content.decode()
    assert "This site tracks your prepared spells. Keep your spellbook in Notes." in html


@pytest.mark.story("U1107")
def test_other_caster_page_has_no_spellbook_line(club, owner, player, login):
    cls = factories.paladin_class(club)
    character = factories.caster(club, owner, [(cls, 5)], charisma=16)
    html = login(player).get(_url(club, character)).content.decode()
    assert "Keep your spellbook in Notes" not in html

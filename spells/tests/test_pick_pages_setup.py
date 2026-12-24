"""Tests of the Choose spells page as a setup step."""

import pytest
from bs4 import BeautifulSoup
from django.urls import reverse

from accounts.models import Membership
from player_characters import setup
from spells import pick_service
from spells.models import Spell
from spells.tests import factories

pytestmark = [pytest.mark.django_db, pytest.mark.story("U810")]


@pytest.fixture
def owner(club, player):
    return Membership.objects.get(user=player, club=club)


@pytest.fixture
def wizard(club, owner):
    cls = factories.wizard_class(club)
    character = factories.caster(club, owner, [(cls, 3)], intelligence=16)
    character.setup_open = True
    character.save(update_fields=["setup_open"])
    key = f"class-{cls.pk}"
    cantrips = [
        Spell.objects.create(club=club, name=f"Cantrip {n}", level=0, edition="2024")
        for n in range(4)
    ]
    leveled = [
        Spell.objects.create(club=club, name=f"Spell {n}", level=1, edition="2024")
        for n in range(7)
    ]
    for spell in cantrips + leveled:
        spell.classes.add(cls)
    return character, key, cantrips, leveled


def _url(club, character):
    return reverse("spells:choose", args=[club.slug, character.pk])


def _soup(response):
    return BeautifulSoup(response.content, "html.parser")


def _post(client, club, character, data):
    return client.post(_url(club, character), data)


def test_setup_shows_the_strip_and_one_h1(club, wizard, player, login):
    character = wizard[0]
    soup = _soup(login(player).get(_url(club, character)))
    assert soup.select_one('nav[aria-label="Setup progress"]')
    assert len(soup.find_all("h1")) == 1
    character.setup_open = False
    character.save(update_fields=["setup_open"])
    soup = _soup(login(player).get(_url(club, character)))
    assert not soup.select_one('nav[aria-label="Setup progress"]')
    assert len(soup.find_all("h1")) == 1


def test_clean_preview_has_one_primary_and_setup_links(club, wizard, player, login):
    character, key, cantrips, _ = wizard
    response = _post(
        login(player),
        club,
        character,
        {f"pick-{key}-cantrip": [str(cantrips[0].pk)], "action": "preview"},
    )
    soup = _soup(response)
    main = soup.find("main")
    primary = main.find_all(class_="btn-primary")
    assert [b.get_text(strip=True) for b in primary] == ["Save and continue"]
    texts = [a.get_text(strip=True) for a in main.find_all("a", class_="btn")]
    assert "Skip for now" in texts and "Finish later" in texts
    preview = main.find("button", string="Preview")
    assert "btn-outline-secondary" in preview["class"]


def test_confirming_every_missing_pick_moves_on(club, wizard, player, login):
    character, key, cantrips, leveled = wizard
    limit = pick_service.limits(character)
    assert limit[(key, "cantrip")] == 3 and limit[(key, "spell")] == 6
    data = {
        f"pick-{key}-cantrip": [str(s.pk) for s in cantrips[:3]],
        f"pick-{key}-spell": [str(s.pk) for s in leveled[:6]],
        "action": "confirm",
    }
    response = _post(login(player), club, character, data)
    following = setup.step_after(character, "spells")
    expected = following.url if following else setup.hub_url(character)
    assert response.status_code == 302 and response.url == expected


def test_partial_confirm_stays_on_the_page(club, wizard, player, login):
    character, key, cantrips, _ = wizard
    data = {f"pick-{key}-cantrip": [str(cantrips[0].pk)], "action": "confirm"}
    response = _post(login(player), club, character, data)
    assert response.status_code == 302 and response.url == _url(club, character)


def test_two_sources_share_one_preview_button(club, owner, player, login):
    wizard = factories.wizard_class(club)
    warlock = factories.warlock_class(club)
    character = factories.caster(
        club, owner, [(wizard, 3), (warlock, 3)], intelligence=16, charisma=16
    )
    one = Spell.objects.create(club=club, name="Wiz One", level=0, edition="2024")
    two = Spell.objects.create(club=club, name="Lock One", level=0, edition="2024")
    one.classes.add(wizard)
    two.classes.add(warlock)
    client = login(player)
    soup = _soup(client.get(_url(club, character)))
    main = soup.find("main")
    assert len(main.find_all("button", string="Preview")) == 1
    assert len(main.find_all("button", class_="btn-primary")) == 1
    data = {
        f"pick-class-{wizard.pk}-cantrip": [str(one.pk)],
        f"pick-class-{warlock.pk}-cantrip": [str(two.pk)],
        "action": "preview",
    }
    body = _post(client, club, character, data).content.decode()
    assert "Wiz One" in body and "Lock One" in body


@pytest.mark.story("U1083")
def test_partial_save_says_how_many_spells_are_owed(club, wizard, player, login):
    character, key, cantrips, _ = wizard
    data = {f"pick-{key}-cantrip": [str(cantrips[0].pk)], "action": "confirm"}
    response = login(player).post(_url(club, character), data, follow=True)
    assert "You still owe 8 spells" in response.content.decode()


@pytest.mark.story("U1083")
def test_button_says_confirm_in_a_level_up_and_save_in_setup(club, wizard, player, login):
    character, key, cantrips, _ = wizard
    data = {f"pick-{key}-cantrip": [str(cantrips[0].pk)], "action": "preview"}
    client = login(player)
    assert "Save and continue" in _post(client, club, character, data).content.decode()
    character.setup_open = False
    character.save(update_fields=["setup_open"])
    body = _post(client, club, character, data).content.decode()
    assert "Confirm" in body and "Save and continue" not in body

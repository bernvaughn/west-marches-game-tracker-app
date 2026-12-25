"""Walk a whole level-up run: level up, hit points, spells, sheet."""

import pytest
from bs4 import BeautifulSoup
from django.urls import reverse

from accounts.models import Membership
from character_build.models import HitPointLevel
from spells.models import CharacterSpell, Spell
from spells.tests import factories

pytestmark = pytest.mark.django_db


@pytest.fixture
def run(club, player):
    """A level 3 wizard with full spells and hit points, ready for level 4."""
    owner = Membership.objects.get(user=player, club=club)
    cls = factories.wizard_class(club)
    hero = factories.caster(club, owner, [(cls, 3)], intelligence=16)
    key = f"class-{cls.pk}"
    cantrips = [
        Spell.objects.create(club=club, name=f"Cantrip {n}", level=0, edition="2024")
        for n in range(5)
    ]
    leveled = [
        Spell.objects.create(club=club, name=f"Spell {n}", level=1, edition="2024")
        for n in range(9)
    ]
    for spell in cantrips + leveled:
        spell.classes.add(cls)
    for spell, kind in [(s, "cantrip") for s in cantrips[:3]] + [(s, "spell") for s in leveled[:6]]:
        CharacterSpell.objects.create(
            character=hero, spell=spell, source_key=key, list=kind, by=owner
        )
    for level in (2, 3):
        HitPointLevel.objects.create(
            character=hero,
            character_class=cls,
            class_level=level,
            method="fixed",
            die=cls.hit_die,
            value=5,
            by=owner,
        )
    hero.setup_open = False
    hero.xp = 2700
    hero.save(update_fields=["setup_open", "xp"])
    return hero, cls, key, cantrips, leveled


def _soup(response):
    return BeautifulSoup(response.content, "html.parser")


def _strip(response):
    nav = _soup(response).select_one('nav[aria-label="Level-up progress"]')
    return nav.find("span").get_text(strip=True) if nav else None


@pytest.mark.story("U1079")
@pytest.mark.story("U1080")
@pytest.mark.story("U1082")
def test_the_run_walks_every_step_and_ends_on_the_sheet(club, player, login, run):
    hero, cls, key, cantrips, leveled = run
    client = login(player)
    hp_url = reverse("character_build:hit_points", args=[club.slug, hero.pk])
    spells_url = reverse("spells:choose", args=[club.slug, hero.pk])
    sheet = reverse("characters:detail", args=[club.slug, hero.pk])

    response = client.post(reverse("characters:level_up", args=[club.slug, hero.pk]), {"level": 4})
    assert response.url == hp_url
    assert _strip(client.get(hp_url)) == "Step 1 of 2: Hit points"

    response = client.post(hp_url, {"action": "choose", f"choose-lv_{cls.pk}_4": "fixed"})
    assert response.url == spells_url
    assert _strip(client.get(spells_url)) == "Step 2 of 2: Spells"

    partial = {
        f"pick-{key}-cantrip": [str(cantrips[3].pk)],
        f"pick-{key}-spell": [],
        "action": "confirm",
    }
    response = client.post(spells_url, partial, follow=True)
    assert response.redirect_chain[-1][0] == spells_url
    assert "You still owe 1 spell" in response.content.decode()

    full = {
        f"pick-{key}-spell": [str(leveled[6].pk)],
        "action": "confirm",
    }
    response = client.post(spells_url, full)
    assert response.url == f"{sheet}?leveled=4"


@pytest.mark.story("U1082")
def test_a_later_spell_save_with_no_run_stays_on_the_page(club, player, login, run):
    hero, cls, key, cantrips, leveled = run
    hero.level = 3
    hero.save(update_fields=["level"])
    CharacterSpell.objects.filter(character=hero, spell=leveled[0]).delete()
    spells_url = reverse("spells:choose", args=[club.slug, hero.pk])
    data = {f"pick-{key}-spell": [str(leveled[0].pk)], "action": "confirm"}
    response = login(player).post(spells_url, data)
    assert response.url == spells_url

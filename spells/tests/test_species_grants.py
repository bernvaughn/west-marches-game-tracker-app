"""Species spell grants on the character sheet and Choose Spells page."""

import pytest
from django.urls import reverse

from accounts.models import Membership
from character_build.build import load_build
from character_build.models import CharacterChoice
from character_options.effects import normalize
from character_options.models import CharacterClass, FeatureOption, OptionFeature, Species
from spells import casting, grants, picks
from spells.models import CharacterSpell, FeatureSpell, Spell
from spells.tests import factories

pytestmark = [pytest.mark.django_db, pytest.mark.story("U820")]


@pytest.fixture
def genasi(club, player):
    owner = Membership.objects.get(user=player, club=club)
    fighter = CharacterClass.objects.create(club=club, name="Fighter", edition="2024")
    species = Species.objects.create(club=club, name="Genasi", edition="2024")
    hero = factories.caster(club, owner, [(fighter, 3)], species_option=species)
    mingle = OptionFeature.objects.create(club=club, species=species, name="Mingle")
    legacy = OptionFeature.objects.create(
        club=club, species=species, name="Elemental Legacy", choice_kind="option", choice_count=1
    )
    effects = normalize([{"target": "spellcasting", "key": "constitution", "amount": "no_slots"}])
    fire = FeatureOption.objects.create(feature=legacy, name="Fire", effects=effects)
    water = FeatureOption.objects.create(feature=legacy, name="Water", effects=effects)
    for feature, option, name, level in [
        (mingle, None, "Light", 1),
        (legacy, fire, "Produce Flame", 1),
        (legacy, water, "Shape Water", 1),
        (legacy, fire, "Burning Hands", 4),
    ]:
        spell = Spell.objects.create(club=club, name=name, level=int(level == 4))
        FeatureSpell.objects.create(feature=feature, option=option, spell=spell, level=level)
    return hero, legacy, fire, water


def test_sheet_shows_active_species_and_option_spells(club, player, login, genasi):
    hero, legacy, fire, water = genasi
    choice = CharacterChoice.objects.create(character=hero, feature=legacy, slot=0, option=fire)
    client = login(player)
    url = reverse("characters:detail", args=[club.slug, hero.pk])
    page = client.get(url)
    assert page.status_code == 200
    for text in ("Light", "from Mingle", "Produce Flame", "from Elemental Legacy: Fire"):
        assert text in page.content.decode()
    assert b"Burning Hands" not in page.content
    assert b"Shape Water" not in page.content
    assert b"Choose spells" not in page.content
    assert b"Cantrips 0, no limit" not in page.content

    hero.level = 4
    hero.save(update_fields=["level"])
    assert b"Burning Hands" in client.get(url).content

    choice.option = water
    choice.save(update_fields=["option"])
    page = client.get(url)
    assert b"Shape Water" in page.content
    assert b"from Elemental Legacy: Water" in page.content
    assert b"Produce Flame" not in page.content
    assert b"Burning Hands" not in page.content


def test_sheet_shows_species_block_without_casting_source(club, player, login, genasi):
    hero, _legacy, _fire, _water = genasi
    page = login(player).get(reverse("characters:detail", args=[club.slug, hero.pk]))
    assert page.status_code == 200
    assert b"Genasi" in page.content
    assert b"from Mingle" in page.content
    assert b"Choose spells" not in page.content


def test_species_grants_use_one_query(genasi, django_assert_num_queries):
    hero, legacy, fire, _water = genasi
    CharacterChoice.objects.create(character=hero, feature=legacy, slot=0, option=fire)
    build = load_build(hero)
    with django_assert_num_queries(1):
        assert {g.source_key for g in grants.for_character(hero, build=build)} == {
            f"feature-{fire.pk}"
        }


def test_species_casting_source_offers_picks_only_to_gm(
    club, player, login, club_admin_client, genasi
):
    hero, legacy, fire, _water = genasi
    CharacterChoice.objects.create(character=hero, feature=legacy, slot=0, option=fire)
    spare = Spell.objects.create(club=club, name="Mage Hand", level=0)
    (source,) = casting.sources(hero)
    assert not picks.can_add(hero.owner, hero, source, "cantrip")

    url = reverse("spells:choose", args=[club.slug, hero.pk])
    field = f"pick-{source.key}-cantrip"
    owner_client = login(player)
    page = owner_client.get(url)
    assert b"from Elemental Legacy: Fire" in page.content
    assert field not in page.context["form"].fields
    assert owner_client.post(url, {field: spare.pk, "action": "confirm"}).status_code == 400
    assert not CharacterSpell.objects.filter(character=hero).exists()

    page = club_admin_client.get(url)
    offered = {spell.name for spell in page.context["form"].spells[field]}
    assert "Mage Hand" in offered
    assert "Produce Flame" not in offered
    assert "Light" not in offered
    assert club_admin_client.post(url, {field: spare.pk, "action": "confirm"}).status_code == 302
    assert CharacterSpell.objects.filter(character=hero, spell=spare).exists()


def test_get_character_includes_species_block_without_casting_source(mcp, gm_connection, genasi):
    hero, _legacy, _fire, _water = genasi
    status, result = mcp(gm_connection[1], "get_character", character_id=hero.pk)
    assert status == 200 and not result.get("isError"), result
    (source,) = result["structuredContent"]["build"]["spellcasting"]["sources"]
    assert source["key"] == f"species-{hero.species_option_id}"
    assert source["label"] == "Genasi"
    assert source["spell_attack"] is None and source["save_dc"] is None
    assert [(g["name"], g["from"]) for g in source["granted"]] == [("Light", "Mingle")]


@pytest.mark.browser
@pytest.mark.parametrize("width", [390, 1280])
def test_species_grants_fit_character_sheet(live_server, club, player, login, genasi, width):
    from playwright.sync_api import sync_playwright

    hero, legacy, fire, _water = genasi
    CharacterChoice.objects.create(character=hero, feature=legacy, slot=0, option=fire)
    session_id = login(player).cookies["sessionid"].value
    url = reverse("characters:detail", args=[club.slug, hero.pk]) + "?tab=spells"
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": width, "height": 800})
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            page.goto(live_server.url + url)
            panel = page.locator('section[aria-labelledby="sheet-spells"]')
            assert panel.get_by_text("Produce Flame").is_visible()
            assert panel.get_by_text("from Elemental Legacy: Fire", exact=True).is_visible()
            assert panel.evaluate("(el) => el.scrollWidth <= el.clientWidth")
        finally:
            browser.close()

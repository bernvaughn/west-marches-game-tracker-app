"""Exercise the parts through the table sheet and GM batch print views."""

import pytest
from bs4 import BeautifulSoup
from django.urls import reverse

from accounts.models import Membership
from character_build.models import CharacterChoice
from character_options.models import OptionFeature, Subclass
from items.models import Item
from ledger.models import LedgerEntry, LedgerLine
from play_tracker.tests import factories
from play_tracker.tests.test_table_sheets import printurl
from spells.models import CharacterSpell, FeatureSpell, Spell
from spells.tests import factories as spell_factories

pytestmark = [pytest.mark.django_db, pytest.mark.story("U791")]


def sheet_html(login, club, player, character):
    path = reverse("play_tracker:table_sheet", args=[club.slug, character.pk])
    response = login(player).get(path)
    assert response.status_code == 200
    return BeautifulSoup(response.content, "html.parser")


def part_names(html):
    return [
        next(
            name.removeprefix("wm-ts-part--")
            for name in part["class"]
            if name.startswith("wm-ts-part--")
        )
        for part in html.select(".wm-ts-part")
    ]


def test_noncaster_prints_owned_items_and_coins(login, club, player, character):
    rope = Item.objects.create(club=club, name="Rope")
    Item.objects.create(club=club, name="Unowned wand")
    entry = LedgerEntry.objects.create(character=character, club=club, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry, item=rope, quantity=3)
    LedgerLine.objects.create(entry=entry, coins=1234)
    factories.potion(club, character, quantity=2)
    html = sheet_html(login, club, player, character)

    assert part_names(html) == ["character", "inventory"]
    assert html.select_one(".wm-ts-notes").find_parent(class_="wm-ts-part--character")
    assert not html.find(string="Unowned wand")
    assert [li.get_text(" ", strip=True) for li in html.select(".wm-ts-coins li")] == [
        "PP 0",
        "GP 12",
        "SP 3",
        "CP 4",
    ]
    rows = {row.th.string: row for row in html.select(".wm-ts-inventory tbody tr") if row.th}
    assert rows["Rope"].td.string == "3"
    assert not rows["Rope"].select(".wm-ts-circle")
    assert len(rows["Potion of Healing"].select(".wm-ts-circle")) == 2


@pytest.mark.parametrize("kind", ["wizard", "warlock", "multiclass"])
def test_caster_parts_show_slots_and_pact(login, club, player, kind):
    owner = Membership.objects.get(user=player, club=club)
    classes = []
    if kind in ("wizard", "multiclass"):
        classes.append((spell_factories.wizard_class(club), 5 if kind == "wizard" else 3))
    if kind in ("warlock", "multiclass"):
        classes.append((spell_factories.warlock_class(club), 3 if kind == "warlock" else 2))
    hero = spell_factories.caster(club, owner, classes)
    for cls, _ in classes:
        cantrip = Spell.objects.create(club=club, name=f"{cls.name} cantrip", level=0)
        CharacterSpell.objects.create(
            character=hero, spell=cantrip, source_key=f"class-{cls.pk}", list="cantrip"
        )
    if kind == "wizard":
        CharacterSpell.objects.create(
            character=hero,
            spell=spell_factories.fireball(club),
            source_key=f"class-{classes[0][0].pk}",
            list="spell",
        )

    html = sheet_html(login, club, player, hero)
    assert part_names(html) == ["character", "inventory", "spells"]
    spells = html.select_one(".wm-ts-spells")
    pact = kind != "wizard"
    assert bool(spells.select_one(".wm-ts-pact")) == pact
    assert bool(html.select_one(".wm-ts-part--character .wm-ts-pact")) == pact
    slot_title = next(
        (
            heading
            for heading in spells.select("h3")
            if heading.span and heading.span.string == "1st level"
        ),
        None,
    )
    if kind == "warlock":
        assert slot_title is None
    else:
        assert len(slot_title.select(".wm-ts-circle")) == 4
    if kind == "wizard":
        assert spells.find(string="Fireball").find_parent("section").h3.span.string == "3rd level"
    if kind == "multiclass":
        assert {row.span.string for row in spells.select("li")} >= {"Wizard", "Warlock"}


def test_granted_spells_print_once_with_their_preparation_mark(login, club, player):
    owner = Membership.objects.get(user=player, club=club)
    hero = factories.wizard(club, owner)
    cls = hero.class_option
    slot = OptionFeature.objects.create(
        club=club, character_class=cls, name="Tradition", choice_kind="subclass", edition="2024"
    )
    subclass = Subclass.objects.create(
        club=club, character_class=cls, name="Tradition of Light", edition="2024"
    )
    feature = OptionFeature.objects.create(
        club=club, subclass=subclass, name="Tradition Spells", edition="2024"
    )
    CharacterChoice.objects.create(character=hero, feature=slot, slot=0, subclass=subclass)
    always = Spell.objects.create(club=club, name="Prepared Light", level=1)
    expanded = Spell.objects.create(club=club, name="Expanded Light", level=1)
    FeatureSpell.objects.create(feature=feature, spell=always, level=1)
    FeatureSpell.objects.create(feature=feature, spell=expanded, level=1, always_prepared=False)
    CharacterSpell.objects.create(
        character=hero, spell=always, source_key=f"class-{cls.pk}", list="spell"
    )
    spells = sheet_html(login, club, player, hero).select_one(".wm-ts-spells")
    rows = spells.find_all(string="Prepared Light")
    assert len(rows) == 1
    assert rows[0].find_parent("li").find(string="Always prepared")
    assert not spells.find(string="Expanded Light")


def test_batch_keeps_each_characters_parts_together(login, club, player, character):
    wizard = factories.wizard(club, character.owner)
    spell = Spell.objects.create(club=club, name="Chosen spell", level=1)
    CharacterSpell.objects.create(
        character=wizard, spell=spell, source_key=f"class-{wizard.class_option_id}", list="spell"
    )
    response = login(player).get(printurl(club, character, wizard))
    assert response.status_code == 200
    html = BeautifulSoup(response.content, "html.parser")
    pages = {
        page.select_one(".wm-ts-name").string: part_names(page)
        for page in html.select(".wm-ts-page")
    }
    assert pages == {
        character.name: ["character", "inventory"],
        wizard.name: ["character", "inventory", "spells"],
    }

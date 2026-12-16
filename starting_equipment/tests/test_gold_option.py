import pytest
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.urls import reverse

from items.models import Item
from ledger.models import LedgerEntry
from player_characters.models import Character
from starting_equipment import services
from starting_equipment.models import (
    StartingEquipmentBackgroundEntry,
    StartingEquipmentBackgroundLine,
    StartingEquipmentClassEntry,
    StartingEquipmentClassLine,
    StartingEquipmentTemplate,
)
from starting_equipment.seeding import seed_default_starting_equipment

pytestmark = [pytest.mark.django_db, pytest.mark.story("U395")]


@pytest.fixture
def kits(club, template, class_option_fighter, bg_option_acolyte):
    sword = Item.objects.create(club=club, name="Test Sword", value_cp=1500)
    book = Item.objects.create(club=club, name="Test Book", value_cp=500)
    cls = StartingEquipmentClassEntry.objects.create(
        template=template, class_option=class_option_fighter, coins_cp=400, gold_option_cp=15500
    )
    StartingEquipmentClassLine.objects.create(class_entry=cls, item=sword)
    bg = StartingEquipmentBackgroundEntry.objects.create(
        template=template, background_option=bg_option_acolyte, coins_cp=800, gold_option_cp=5000
    )
    StartingEquipmentBackgroundLine.objects.create(background_entry=bg, item=book)
    return cls, bg


@pytest.fixture
def hero(club, player, class_option_fighter, bg_option_acolyte):
    return Character.objects.create(
        club=club,
        owner=club.memberships.get(user=player),
        name="Hero",
        char_class="Fighter",
        class_option=class_option_fighter,
        background="Acolyte",
        background_option=bg_option_acolyte,
    )


def _granted(entry):
    lines = list(entry.lines.all())
    return sum(ln.coins for ln in lines), sorted(ln.item.name for ln in lines if ln.item)


@pytest.mark.parametrize(
    "take, coins, items",
    [
        ((), 1200, ["Test Book", "Test Sword"]),
        (("class", "background"), 20500, []),
        (("class",), 16300, ["Test Book"]),
        (("background",), 5400, ["Test Sword"]),
    ],
)
def test_kit_gold_and_mixed(kits, hero, template, take, coins, items):
    result = services.claim_starting_equipment(hero, template, None, take_gold=frozenset(take))
    assert _granted(result.entry) == (coins, items)
    assert ("gold instead" in result.entry.note) == bool(take)


def test_blank_amount_offers_no_gold(kits, hero, template):
    cls, bg = kits
    cls.gold_option_cp = None
    cls.save()
    assert set(services.gold_options(hero, template)) == {"background"}
    with pytest.raises(services.InvalidChoices):
        services.claim_starting_equipment(hero, template, None, take_gold=frozenset({"class"}))
    assert not LedgerEntry.objects.filter(character=hero).exists()


def test_second_request_does_not_pay_twice(kits, hero, template):
    gold = frozenset({"class"})
    services.claim_starting_equipment(hero, template, None, take_gold=gold)
    with pytest.raises(services.AlreadyClaimed):
        services.claim_starting_equipment(hero, template, None, take_gold=gold)
    assert LedgerEntry.objects.filter(character=hero).count() == 1


def test_player_picks_on_the_choices_page(kits, hero, club, login, player):
    client = login(player)
    claim = reverse("starting_equipment:claim", args=[club.slug, hero.pk])
    url = reverse("starting_equipment:choices", args=[club.slug, hero.pk])
    assert client.post(claim).url == url
    page = client.get(url).content.decode()
    assert "Gold only" in page and "Test Sword" in page
    assert client.post(url, {"take_class": "gold", "take_background": "kit"}).status_code == 302
    assert _granted(LedgerEntry.objects.get(character=hero)) == (16300, ["Test Book"])


def test_seeded_2024_template_has_amounts_and_catch_up_fills_blanks(club):
    seed_default_starting_equipment(club)
    entries = StartingEquipmentClassEntry.objects.filter(template__club=club)
    new = StartingEquipmentTemplate.objects.get(club=club, name="2024 D&D Default")
    fighter = entries.get(template=new, class_option__name="Fighter")
    assert fighter.gold_option_cp
    assert not entries.exclude(template=new).filter(gold_option_cp__isnull=False).exists()
    wanted, fighter.gold_option_cp = fighter.gold_option_cp, None
    fighter.save()
    call_command("seed_gold_options", "--all")
    fighter.refresh_from_db()
    assert fighter.gold_option_cp is None
    call_command("seed_gold_options", "--all", "--apply")
    fighter.refresh_from_db()
    assert fighter.gold_option_cp == wanted


def test_gold_no_longer_offered_is_refused_not_swapped_for_the_kit(kits, hero, club, login, player):
    cls, _bg = kits
    cls.gold_option_cp = None
    cls.save()
    url = reverse("starting_equipment:choices", args=[club.slug, hero.pk])
    page = login(player).post(url, {"take_class": "gold", "take_background": "gold"})
    assert "Gold is no longer offered for your class" in page.content.decode()
    assert not LedgerEntry.objects.filter(character=hero).exists()


def test_catch_up_skips_clubs_without_the_2014_template(club):
    seed_default_starting_equipment(club)
    StartingEquipmentTemplate.objects.filter(club=club, name="2014 D&D Default").delete()
    entries = StartingEquipmentClassEntry.objects.filter(template__club=club)
    entries.update(gold_option_cp=None)
    call_command("seed_gold_options", "--all", "--apply")
    assert not entries.filter(gold_option_cp__isnull=False).exists()


def test_zero_gold_is_rejected(kits):
    cls, _bg = kits
    cls.gold_option_cp = 0
    with pytest.raises(ValidationError):
        cls.full_clean()

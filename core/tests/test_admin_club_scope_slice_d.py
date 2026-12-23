"""Slice D of admin club scoping: map, shops, quests, downtime, wishlist, starting gear."""

import datetime
from types import SimpleNamespace

import pytest

from accounts.models import Membership, Message, User
from character_options.models import Background, CharacterClass
from core.tests.admin_club_scope import assert_club_scoped
from downtime.models import (
    AdventureChoice,
    AdventureOutcome,
    AdventurePrompt,
    AdventureRun,
    AdventureRunStep,
    DowntimeAction,
    DowntimeEntry,
    DowntimeEntryItem,
    DowntimePointEntry,
    DowntimeResult,
)
from items.models import Item, ItemTag
from map.models import (
    CreditGrant,
    Encounter,
    FoundMark,
    HexMap,
    Location,
    LocationCredit,
    Tile,
    TileVisit,
)
from player_characters.models import Character
from quests.models import Quest, QuestCompletion, QuestRequirement, QuestReward
from shops.models import (
    FavoriteShop,
    Shop,
    ShopBuyEntry,
    ShopBuyTagEntry,
    ShopDepartment,
    ShopStock,
    ShopVisit,
)
from starting_equipment.models import (
    MagicEntitlement,
    MagicItemStartingOption,
    MagicStartingSlot,
    StartingEquipmentBackgroundEntry,
    StartingEquipmentBackgroundLine,
    StartingEquipmentClassEntry,
    StartingEquipmentClassLine,
    StartingEquipmentLevelCoins,
    StartingEquipmentRequest,
    StartingEquipmentTemplate,
)
from wishlist.models import WishlistEntry

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1052")]


def _ctx(club, tag):
    """Make the parents a row in ``club`` needs; ``tag`` keeps names unique."""
    user = User.objects.create_user(f"{tag}@example.com", password="pw", display_name=tag)
    membership = Membership.objects.create(user=user, club=club)
    character = Character.objects.create(club=club, owner=membership, name=f"Hero {tag}")
    hex_map = HexMap.objects.create(club=club, name=f"Map {tag}")
    tile = Tile.objects.create(map=hex_map, q=1, r=1)
    location = Location.objects.create(tile=tile, name=f"Place {tag}")
    shop = Shop.objects.create(club=club, name=f"Shop {tag}")
    quest = Quest.objects.create(club=club, name=f"Quest {tag}")
    action = DowntimeAction.objects.create(club=club, name=f"Action {tag}")
    entry = DowntimeEntry.objects.create(action=action, label=f"Entry {tag}")
    prompt = AdventurePrompt.objects.create(action=action, text=f"Prompt {tag}")
    template = StartingEquipmentTemplate.objects.create(club=club, name=f"Kit {tag}")
    char_class = CharacterClass.objects.create(club=club, name=f"Class {tag}")
    background = Background.objects.create(club=club, name=f"Background {tag}")
    return SimpleNamespace(
        club=club,
        membership=membership,
        character=character,
        item=Item.objects.create(club=club, name=f"Rope {tag}", value_cp=100),
        tag=ItemTag.objects.create(club=club, name=f"Tag {tag}"),
        hex_map=hex_map,
        tile=tile,
        location=location,
        shop=shop,
        quest=quest,
        action=action,
        entry=entry,
        prompt=prompt,
        template=template,
        char_class=char_class,
        background=background,
    )


def _class_entry(c):
    return StartingEquipmentClassEntry.objects.create(
        template=c.template, class_option=c.char_class, gold_option_cp=100
    )


def _background_entry(c):
    return StartingEquipmentBackgroundEntry.objects.create(
        template=c.template, background_option=c.background, gold_option_cp=100
    )


def _run(c):
    return AdventureRun.objects.create(character=c.character, action=c.action)


BUILDERS = {
    "Tile": lambda c: c.tile,
    "Location": lambda c: c.location,
    "Encounter": lambda c: Encounter.objects.create(location=c.location),
    "LocationCredit": lambda c: LocationCredit.objects.create(location=c.location, kind="explored"),
    "CreditGrant": lambda c: CreditGrant.objects.create(
        credit=LocationCredit.objects.create(location=c.location, kind="explored"),
        character=c.character,
        source_message=Message.objects.create(club=c.club, sender=c.membership, body="Hi"),
    ),
    "FoundMark": lambda c: FoundMark.objects.create(
        location=c.location, character=c.character, date=datetime.date(2024, 1, 1)
    ),
    "TileVisit": lambda c: TileVisit.objects.create(
        map=c.hex_map, q=2, r=2, character=c.character, date=datetime.date(2024, 1, 1)
    ),
    "ShopDepartment": lambda c: ShopDepartment.objects.create(shop=c.shop, tag=c.tag, position=1),
    "ShopBuyEntry": lambda c: ShopBuyEntry.objects.create(shop=c.shop, item=c.item),
    "ShopBuyTagEntry": lambda c: ShopBuyTagEntry.objects.create(shop=c.shop, tag=c.tag),
    "ShopStock": lambda c: ShopStock.objects.create(shop=c.shop, item=c.item),
    "ShopVisit": lambda c: ShopVisit.objects.create(character=c.character, shop=c.shop),
    "FavoriteShop": lambda c: FavoriteShop.objects.create(
        character=c.character, content_object=c.shop
    ),
    "QuestRequirement": lambda c: QuestRequirement.objects.create(quest=c.quest, item=c.item),
    "QuestReward": lambda c: QuestReward.objects.create(quest=c.quest),
    "QuestCompletion": lambda c: QuestCompletion.objects.create(
        quest=c.quest, character=c.character, date=datetime.date(2024, 1, 1)
    ),
    "DowntimePointEntry": lambda c: DowntimePointEntry.objects.create(
        character=c.character, delta=1, kind="award"
    ),
    "DowntimeResult": lambda c: DowntimeResult.objects.create(
        character=c.character, action=c.action, entry=c.entry
    ),
    "DowntimeEntry": lambda c: c.entry,
    "DowntimeEntryItem": lambda c: DowntimeEntryItem.objects.create(entry=c.entry, item=c.item),
    "AdventurePrompt": lambda c: c.prompt,
    "AdventureOutcome": lambda c: AdventureOutcome.objects.create(action=c.action),
    "AdventureChoice": lambda c: AdventureChoice.objects.create(
        prompt=c.prompt,
        label="Go",
        outcome=AdventureOutcome.objects.create(action=c.action),
    ),
    "AdventureRun": _run,
    "AdventureRunStep": lambda c: AdventureRunStep.objects.create(
        run=_run(c), order=1, prompt_text="Prompt", choice_label="Go"
    ),
    "WishlistEntry": lambda c: WishlistEntry.objects.create(character=c.character, item=c.item),
    "StartingEquipmentClassEntry": _class_entry,
    "StartingEquipmentClassLine": lambda c: StartingEquipmentClassLine.objects.create(
        class_entry=_class_entry(c), item=c.item
    ),
    "StartingEquipmentBackgroundEntry": _background_entry,
    "StartingEquipmentBackgroundLine": lambda c: StartingEquipmentBackgroundLine.objects.create(
        background_entry=_background_entry(c), item=c.item
    ),
    "StartingEquipmentLevelCoins": lambda c: StartingEquipmentLevelCoins.objects.create(
        template=c.template, level=1, coins_cp=100
    ),
    "MagicItemStartingOption": lambda c: MagicItemStartingOption.objects.create(
        template=c.template, item=c.item
    ),
    "MagicEntitlement": lambda c: MagicEntitlement.objects.create(
        template=c.template, min_level=2, max_level=5, rarity="common", count=1
    ),
    "MagicStartingSlot": lambda c: MagicStartingSlot.objects.create(
        character=c.character, rarity="common", position=1
    ),
    "StartingEquipmentRequest": lambda c: StartingEquipmentRequest.objects.create(
        club=c.club, character=c.character, item=c.item
    ),
}


@pytest.mark.parametrize("name", sorted(BUILDERS))
def test_slice_d_admin_is_club_scoped(name, login, site_admin, club, other_club):
    build = BUILDERS[name]
    obj = build(_ctx(club, "a"))
    other_obj = build(_ctx(other_club, "b"))
    assert_club_scoped(login(site_admin), obj, club, other_obj)


def test_club_filtered_changelist_does_not_query_per_row(
    login, site_admin, club, django_assert_max_num_queries
):
    for tag in ("a", "b", "c"):
        BUILDERS["CreditGrant"](_ctx(club, tag))
    client = login(site_admin)
    with django_assert_max_num_queries(20):
        response = client.get(
            "/admin/map/creditgrant/", {"credit__location__tile__map__club__id__exact": club.pk}
        )
    assert response.status_code == 200

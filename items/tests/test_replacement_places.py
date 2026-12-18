"""Every place a retired item can sit, and what retire_with_replacement does with it."""

import pytest
from django.utils import timezone

from accounts.models import Membership, Message, User
from character_options.models import Background, CharacterClass
from downtime.models import DowntimeAction, DowntimeEntry, DowntimeEntryItem
from goals.models import ClubGoal, GoalItemNeed
from items.models import ContainerSlot, ContainerSlotOption, Item
from items.replacement import ReplacementSpec, retire_with_replacement
from items.tests.factories import add_slot, make_container
from ledger.models import LootParcel, LootParcelLine
from ledger.services import Line, item_quantities, record
from player_characters.models import Character, FavoriteItem, ItemNote, JunkMark
from quests.models import Quest, QuestRequirement, QuestReward
from rewards.models import RewardRequest, RewardRequestLine
from shops.models import Shop, ShopBuyEntry, ShopStock
from starting_equipment.models import (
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

pytestmark = [pytest.mark.django_db, pytest.mark.story("U711")]


@pytest.fixture
def old(club):
    return Item.objects.create(club=club, name="Old Sword", value_cp=100)


@pytest.fixture
def new(club):
    return Item.objects.create(club=club, name="New Sword", value_cp=100)


@pytest.fixture
def swap(club, club_admin, old, new):
    def run():
        return retire_with_replacement(club, old, ReplacementSpec(item=new), club_admin)

    return run


def make_character(club, name):
    user = User.objects.create_user(f"{name}@example.com", password="pw", display_name=name)
    owner = Membership.objects.create(user=user, club=club)
    return Character.objects.create(club=club, owner=owner, name=name)


def reload(obj):
    return type(obj).objects.get(pk=obj.pk)


def test_dead_archived_and_locked_characters_are_swapped_too(club, old, new, character, swap):
    dead = make_character(club, "Dead")
    dead.died_at = timezone.now()
    dead.archived_at = timezone.now()
    dead.save()
    for c in (character, dead):
        record(c, "award", [Line(item=old, quantity=2)])
    swap()
    assert item_quantities(character) == {new.pk: 2}
    assert item_quantities(dead) == {new.pk: 2}


def test_container_options_follow_but_the_containers_own_slots_stay(club, swap):
    old_box = make_container(club, "Old Box")
    new_box = make_container(club, "New Box")
    other_box = make_container(club, "Other Box")
    add_slot(old_box, [(other_box, 1, 1, 1)])
    new_slot = add_slot(new_box, [(other_box, 1, 1, 1)])
    holder = make_container(club, "Holder")
    add_slot(holder, [old_box])
    retire_with_replacement(club, old_box, ReplacementSpec(item=new_box), None)
    assert ContainerSlotOption.objects.filter(item=new_box).count() == 1
    assert ContainerSlotOption.objects.filter(item=old_box).count() == 0
    assert ContainerSlot.objects.filter(container=old_box).count() == 1
    assert ContainerSlot.objects.filter(container=new_box).get() == new_slot


def test_stall_marks_move_and_add_on_a_clash(club, old, new, character, swap):
    other = make_character(club, "Bram")
    moved = JunkMark.objects.create(character=character, item=old, quantity=2)
    JunkMark.objects.create(character=other, item=old, quantity=2)
    kept = JunkMark.objects.create(character=other, item=new, quantity=3)
    result = swap()
    assert reload(moved).item_id == new.pk
    assert reload(kept).quantity == 5
    assert JunkMark.objects.filter(item=old).count() == 0
    assert result["moved"]["JunkMark"] == [moved.pk]


def test_shop_stock_follows_and_merges_with_a_blank_quantity_winning(club, old, new, swap):
    shop, other_shop, third = (Shop.objects.create(club=club, name=n) for n in "ABC")
    alone = ShopStock.objects.create(shop=shop, item=old, quantity=2)
    ShopStock.objects.create(shop=other_shop, item=old, quantity=2)
    unlimited = ShopStock.objects.create(shop=other_shop, item=new, quantity=None)
    ShopStock.objects.create(shop=third, item=old, quantity=2)
    summed = ShopStock.objects.create(shop=third, item=new, quantity=4)
    other_bundle = ShopStock.objects.create(shop=third, item=old, bundle_units=5, quantity=1)
    swap()
    assert reload(alone).item_id == new.pk
    assert reload(unlimited).quantity is None
    assert reload(summed).quantity == 6
    assert reload(other_bundle).item_id == new.pk
    assert ShopStock.objects.filter(item=old).count() == 0


def test_shop_buy_list_follows_and_drops_the_old_row_on_a_clash(club, old, new, swap):
    shop, other_shop = (
        Shop.objects.create(club=club, name="A"),
        Shop.objects.create(club=club, name="B"),
    )
    moved = ShopBuyEntry.objects.create(shop=shop, item=old, buy_percent=50)
    ShopBuyEntry.objects.create(shop=other_shop, item=old, buy_percent=10)
    kept = ShopBuyEntry.objects.create(shop=other_shop, item=new, buy_percent=70)
    swap()
    assert reload(moved).item_id == new.pk
    assert reload(kept).buy_percent == 70
    assert ShopBuyEntry.objects.filter(item=old).count() == 0


def test_notes_move_and_append_on_a_clash_cut_at_1000(club, old, new, character, swap):
    other = make_character(club, "Bram")
    third = make_character(club, "Cato")
    moved = ItemNote.objects.create(character=character, item=old, text="plain")
    ItemNote.objects.create(character=other, item=old, text="old text")
    merged = ItemNote.objects.create(character=other, item=new, text="new text")
    ItemNote.objects.create(character=third, item=old, text="b" * 900)
    long = ItemNote.objects.create(character=third, item=new, text="a" * 900)
    result = swap()
    assert reload(moved).item_id == new.pk
    assert reload(merged).text == "new text\nold text"
    assert len(reload(long).text) == 1000
    assert result["moved"]["ItemNote"] == [moved.pk]


def test_favourites_move_and_drop_the_old_row_on_a_clash(club, old, new, character, swap):
    other = make_character(club, "Bram")
    moved = FavoriteItem.objects.create(character=character, item=old)
    FavoriteItem.objects.create(character=other, item=old)
    kept = FavoriteItem.objects.create(character=other, item=new)
    result = swap()
    assert reload(moved).item_id == new.pk
    assert reload(kept).item_id == new.pk
    assert FavoriteItem.objects.filter(item=old).count() == 0
    assert result["moved"]["FavoriteItem"] == [moved.pk]


def test_wish_lists_follow_and_drop_the_old_row_on_a_clash(club, old, new, character, swap):
    other = make_character(club, "Bram")
    moved = WishlistEntry.objects.create(character=character, item=old)
    WishlistEntry.objects.create(character=other, item=old)
    WishlistEntry.objects.create(character=other, item=new)
    swap()
    assert reload(moved).item_id == new.pk
    assert WishlistEntry.objects.filter(item=old).count() == 0
    assert WishlistEntry.objects.filter(item=new).count() == 2


def test_loot_parcels_follow_and_add_quantities_on_a_clash(club, old, new, swap):
    one, two = (
        LootParcel.objects.create(club=club, name="One"),
        LootParcel.objects.create(club=club, name="Two"),
    )
    moved = LootParcelLine.objects.create(parcel=one, item=old, quantity=2)
    LootParcelLine.objects.create(parcel=two, item=old, quantity=2)
    summed = LootParcelLine.objects.create(parcel=two, item=new, quantity=3)
    swap()
    assert reload(moved).item_id == new.pk
    assert reload(summed).quantity == 5
    assert LootParcelLine.objects.filter(item=old).count() == 0


@pytest.fixture
def template(club):
    return StartingEquipmentTemplate.objects.create(club=club, name="Default")


def test_starting_equipment_lines_options_and_coin_bags_follow(club, old, new, template, swap):
    class_entry = StartingEquipmentClassEntry.objects.create(
        template=template,
        class_option=CharacterClass.objects.create(club=club, name="Fighter"),
        min_level=1,
        max_level=20,
        coins_cp=0,
    )
    class_line = StartingEquipmentClassLine.objects.create(class_entry=class_entry, item=old)
    background_entry = StartingEquipmentBackgroundEntry.objects.create(
        template=template,
        background_option=Background.objects.create(club=club, name="Soldier"),
    )
    background_line = StartingEquipmentBackgroundLine.objects.create(
        background_entry=background_entry, item=old
    )
    moved_option = MagicItemStartingOption.objects.create(template=template, item=old)
    other_template = StartingEquipmentTemplate.objects.create(club=club, name="Other")
    MagicItemStartingOption.objects.create(template=other_template, item=old)
    MagicItemStartingOption.objects.create(template=other_template, item=new)
    bag = StartingEquipmentLevelCoins.objects.create(
        template=template, level=2, coins_cp=100, coin_bag=old
    )
    swap()
    for row in (class_line, background_line, moved_option):
        assert reload(row).item_id == new.pk
    assert reload(bag).coin_bag_id == new.pk
    assert MagicItemStartingOption.objects.filter(item=old).count() == 0
    assert MagicItemStartingOption.objects.filter(item=new).count() == 2


def test_requested_magic_slots_follow_and_picked_slots_stay(club, old, new, character, swap):
    requested = MagicStartingSlot.objects.create(
        character=character, rarity="rare", position=1, state="requested", item=old
    )
    picked = MagicStartingSlot.objects.create(
        character=character, rarity="rare", position=2, state="picked", item=old
    )
    swap()
    assert reload(requested).item_id == new.pk
    assert reload(picked).item_id == old.pk


def test_pending_starting_requests_follow_and_decided_ones_stay(club, old, new, character, swap):
    pending = StartingEquipmentRequest.objects.create(club=club, character=character, item=old)
    decided = StartingEquipmentRequest.objects.create(
        club=club, character=character, item=old, status="approved"
    )
    swap()
    assert reload(pending).item_id == new.pk
    assert reload(decided).item_id == old.pk


def test_open_reward_request_lines_follow_and_decided_ones_stay(club, old, new, character, swap):
    def make_request(decided_at):
        message = Message.objects.create(
            club=club,
            sender=character.owner,
            character=character,
            body="Rewards.",
            kind=Message.Kind.REWARD_REQUEST,
        )
        request = RewardRequest.objects.create(
            club=club, message=message, character=character, decided_at=decided_at
        )
        return RewardRequestLine.objects.create(request=request, item=old)

    open_line = make_request(None)
    decided_line = make_request(timezone.now())
    swap()
    assert reload(open_line).item_id == new.pk
    assert reload(decided_line).item_id == old.pk


def test_quest_requirements_and_rewards_follow(club, old, new, swap):
    quest = Quest.objects.create(club=club, name="Quest")
    requirement = QuestRequirement.objects.create(quest=quest, item=old)
    reward = QuestReward.objects.create(quest=quest, item=old, quantity=1)
    swap()
    assert reload(requirement).item_id == new.pk
    assert reload(reward).item_id == new.pk


def test_downtime_rewards_follow(club, old, new, swap):
    action = DowntimeAction.objects.create(club=club, name="Work", cost=1, description="x")
    entry = DowntimeEntry.objects.create(action=action, label="Loot")
    row = DowntimeEntryItem.objects.create(entry=entry, item=old)
    swap()
    assert reload(row).item_id == new.pk


def test_unfinished_goals_follow_and_finished_goals_stay(club, old, new, swap):
    open_goal = ClubGoal.objects.create(club=club, name="Open")
    clash_goal = ClubGoal.objects.create(club=club, name="Clash")
    done = ClubGoal.objects.create(club=club, name="Done", status="finished")
    moved = GoalItemNeed.objects.create(goal=open_goal, item=old, quantity=1)
    GoalItemNeed.objects.create(goal=clash_goal, item=old, quantity=2)
    summed = GoalItemNeed.objects.create(goal=clash_goal, item=new, quantity=3)
    stays = GoalItemNeed.objects.create(goal=done, item=old, quantity=1)
    swap()
    assert reload(moved).item_id == new.pk
    assert reload(summed).quantity == 5
    assert reload(stays).item_id == old.pk


def test_other_items_that_leave_it_behind_follow(club, old, new, swap):
    flask = Item.objects.create(club=club, name="Flask", leaves_behind=old, leaves_behind_qty=2)
    swap()
    flask.refresh_from_db()
    assert flask.leaves_behind_id == new.pk
    assert flask.leaves_behind_qty == 2


def test_items_made_from_it_and_history_stay(club, old, new, character, swap):
    from items.enchanting import get_or_create_generated_item
    from items.tests.factories import make_enchantment

    generated = get_or_create_generated_item(old, make_enchantment(club))
    record(character, "award", [Line(item=old, quantity=1)])
    swap()
    generated.refresh_from_db()
    assert generated.base_item_id == old.pk
    from ledger.models import LedgerLine

    assert LedgerLine.objects.filter(item=old, quantity=1).count() == 1
    assert Item.objects.filter(pk=old.pk).exists()


def test_other_clubs_rows_are_not_touched(club, other_club, old, new, swap):
    foreign_old = Item.objects.create(club=other_club, name="Old Sword")
    foreign_char = make_character(other_club, "Far")
    record(foreign_char, "award", [Line(item=foreign_old, quantity=1)])
    swap()
    assert item_quantities(foreign_char) == {foreign_old.pk: 1}

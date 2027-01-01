import datetime

import pytest
from django.contrib.contenttypes.models import ContentType
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from accounts.demo import DEMO_LOGINS
from accounts.models import Club, Membership, Message, SiteFeedback, User, WhitelistEntry
from agent_access.models import (
    AgentConnection,
    ProposedBatch,
    ProposedChange,
    ProposedItem,
    ProposedLine,
)
from downtime.models import DowntimePointRequest
from items.models import ClubWeightSettings, ContainerSlot, ContainerSlotOption, Item, ItemTag
from items.opening import OpenError, open_container
from ledger.models import LedgerEntry, LedgerLine
from ledger.services import available_items, coin_balance
from mail.models import ClubMailSettings
from map.models import HexMap, Location, Tile, TileVisit, XPLevel
from play_sessions.models import (
    AttendanceHint,
    PlayerRSVP,
    PlaySession,
    SessionAttendance,
    SessionAward,
    SessionSettings,
)
from player_characters.models import (
    Character,
    CharacterStatusChange,
    FavoriteItem,
    ItemNote,
    JunkMark,
    SelectedCharacter,
)
from player_characters.sheet import xp_progress
from player_items.models import PlayerItem, PlayerItemChange, PlayerNotice
from quests.models import Quest, QuestRequirement, QuestReward
from shops.buying import buy
from shops.models import FavoriteShop, Rotation, Shop, ShopStock
from starting_equipment.models import (
    MagicItemRequest,
    MagicItemStartingOption,
    MagicStartingSlot,
    StartingEquipmentBackgroundLine,
    StartingEquipmentClassLine,
    StartingEquipmentRequest,
    StartingEquipmentTemplate,
)

pytestmark = [pytest.mark.story("FOUNDATION"), pytest.mark.django_db]

MODELS = [
    User,
    Club,
    Membership,
    Character,
    Item,
    ItemTag,
    Shop,
    ShopStock,
    Rotation,
    Quest,
    QuestRequirement,
    QuestReward,
    HexMap,
    Tile,
    Location,
    TileVisit,
    XPLevel,
    LedgerEntry,
    LedgerLine,
    ContainerSlot,
    ContainerSlotOption,
    StartingEquipmentClassLine,
    StartingEquipmentBackgroundLine,
    ItemNote,
    DowntimePointRequest,
    StartingEquipmentRequest,
    MagicItemRequest,
    MagicItemStartingOption,
    MagicStartingSlot,
    SiteFeedback,
    WhitelistEntry,
    PlaySession,
    PlayerRSVP,
    SessionAttendance,
    SessionAward,
    SessionSettings,
    AttendanceHint,
    PlayerItem,
    PlayerItemChange,
    PlayerNotice,
    CharacterStatusChange,
    FavoriteItem,
    FavoriteShop,
    ClubWeightSettings,
    ClubMailSettings,
    AgentConnection,
    ProposedBatch,
    ProposedChange,
    ProposedItem,
    ProposedLine,
]


def counts():
    return [m.objects.count() for m in MODELS]


def test_seed_twice_is_idempotent(capsys):
    call_command("seed_demo")
    first = counts()
    assert all(first)
    call_command("seed_demo")
    assert counts() == first
    out = capsys.readouterr().out
    assert "Password for all:" in out
    assert "demo-password" not in out
    for email, _ in DEMO_LOGINS:
        assert email in out


def test_demo_club_owner_is_site_admin_on_unlimited(capsys):
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    assert club.owner.email == "admin@example.com"
    assert club.owner.plan == "unlimited"
    call_command("seed_demo")
    club.refresh_from_db()
    assert club.owner.email == "admin@example.com"
    assert club.owner.plan == "unlimited"


def test_demo_club_owner_set_by_hand_stays(capsys):
    call_command("seed_demo")
    other = User.objects.get(email="gm@example.com")
    other.plan = "unlimited"
    other.save(update_fields=["plan"])
    Club.objects.filter(slug="demo").update(owner=other)
    call_command("seed_demo")
    assert Club.objects.get(slug="demo").owner == other


def test_no_site_admin_leaves_demo_club_ownerless(capsys):
    call_command("seed_demo", no_site_admin=True, unusable_passwords=True)
    assert Club.objects.get(slug="demo").owner_id is None


def test_balances_and_shops():
    call_command("seed_demo")
    assert coin_balance(Character.objects.get(name="Aria Windrunner")) == 5200
    assert coin_balance(Character.objects.get(name="Borin Stonefist")) == 2800
    today = datetime.date.today()
    rotations = Rotation.objects.all()
    assert rotations.filter(close_date__isnull=True, open_date__lte=today).exists()
    assert rotations.filter(close_date__gte=today, open_date__lte=today).exists()
    assert ShopStock.objects.filter(quantity__isnull=True).exists()
    assert ShopStock.objects.filter(quantity__isnull=False).exists()


def _printed_password(capsys):
    out = capsys.readouterr().out
    for line in out.splitlines():
        if line.startswith("Password for all:"):
            return line.split(":", 1)[1].strip()
    raise AssertionError("seed output did not print a one-time password")


@pytest.mark.parametrize("email", [e for e, _ in DEMO_LOGINS])
def test_demo_logins(client, email, capsys):
    call_command("seed_demo")
    assert client.login(username=email, password=_printed_password(capsys))
    # Follow redirect to dashboard for players
    response = client.get("/c/demo/", follow=True)
    assert response.status_code == 200


def test_demo_shop_silhouettes_idempotent():
    call_command("seed_demo")
    got = dict(Shop.objects.values_list("name", "silhouette"))
    assert got["The Rusty Lantern"] == "burly_innkeeper"
    assert got["Wandering Caravan"] == "veiled_merchant"
    assert got["General Store"] == "halfling_grocer"
    # A pre-U36 database. The General Store seeder never edits an existing shop,
    # so leave it out of the reset-and-restore check.
    Shop.objects.exclude(name="General Store").update(silhouette=Shop.Silhouette.HOODED_TRADER)
    call_command("seed_demo")
    assert dict(Shop.objects.values_list("name", "silhouette")) == got
    call_command("seed_demo")
    assert dict(Shop.objects.values_list("name", "silhouette")) == got


def test_seed_demo_creates_starting_equipment_template():
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    template = StartingEquipmentTemplate.objects.get(club=club, name="2024 D&D Default")
    assert template.is_active
    assert template.class_entries.exists()
    assert template.background_entries.exists()
    assert template.level_coins.exists()
    # Check that level rows carry a bag with 0 flat coins
    from starting_equipment.coin_bags import bag_for_level

    for level in range(2, 21):
        lc = template.level_coins.get(level=level)
        assert lc.coins_cp == 0
        assert lc.coin_bag is not None
        assert lc.coin_bag.name == bag_for_level(level).name
    # Level 1 has no row
    assert not template.level_coins.filter(level=1).exists()


def test_seed_demo_twice_does_not_duplicate_template():
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    template = StartingEquipmentTemplate.objects.get(club=club, name="2024 D&D Default")
    class_count = template.class_entries.count()
    background_count = template.background_entries.count()
    level_coins_count = template.level_coins.count()
    entitlement_count = template.magic_entitlements.count()

    call_command("seed_demo")

    assert StartingEquipmentTemplate.objects.filter(club=club, name="2024 D&D Default").count() == 1
    template.refresh_from_db()
    assert template.class_entries.count() == class_count
    assert template.background_entries.count() == background_count
    assert template.level_coins.count() == level_coins_count
    assert template.magic_entitlements.count() == entitlement_count


def test_demo_character_shows_claim_button_for_owner(client):
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    alice = User.objects.get(email="alice@example.com")
    aria = Character.objects.get(club=club, name="Aria Windrunner")
    assert aria.char_class
    assert not aria.starting_equipment_claimed

    client.force_login(alice)
    response = client.get(
        reverse(
            "characters:detail",
            kwargs={"club_slug": club.slug, "pk": aria.pk},
        )
    )
    assert response.status_code == 200
    assert response.context["can_claim_starting_equipment"] is True


def test_seed_demo_packs_are_openable_containers():
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    for name in ("Explorer's Pack", "Priest's Pack", "Dungeoneer's Pack"):
        pack = Item.objects.get(club=club, name=name)
        assert pack.is_container, name
        assert pack.slots.exists(), name
    assert StartingEquipmentClassLine.objects.filter(
        class_entry__template__club=club, is_choice=True
    ).exists()


def test_tilda_has_unopened_priests_pack_that_opens():
    call_command("seed_demo")
    call_command("seed_demo")  # the gear note guard keeps it to one pack
    club = Club.objects.get(slug="demo")
    tilda = Character.objects.get(club=club, name="Tilda Brightwater")
    assert tilda.owner.user.email == "bob@example.com"
    assert not tilda.starting_equipment_claimed
    pack = Item.objects.get(club=club, name="Priest's Pack")
    assert available_items(tilda).get(pack.pk) == 1
    assert not LedgerEntry.objects.filter(character=tilda, kind=LedgerEntry.Kind.OPENED).exists()

    # Locked: the pack cannot be opened until starting items are claimed.
    with pytest.raises(OpenError, match="cannot trade yet"):
        open_container(tilda, pack, tilda.owner.user)
    assert not LedgerEntry.objects.filter(character=tilda, kind=LedgerEntry.Kind.OPENED).exists()

    # After claiming starting equipment, the pack opens normally.
    tilda.starting_equipment_claimed = True
    tilda.save()
    opening = open_container(tilda, pack, tilda.owner.user)
    assert opening.result
    held = available_items(tilda)
    assert held.get(pack.pk, 0) == 0
    assert held[Item.objects.get(club=club, name="Holy Water").pk] == 1


def test_stacked_items_exist():
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    parchment = Item.objects.get(club=club, name="Parchment")
    cord = Item.objects.get(club=club, name="Hempen cord")
    assert parchment.is_stacked
    assert parchment.unit_name == "sheet"
    assert parchment.value_units == 10
    assert cord.is_stacked
    assert cord.unit_name == "ft"
    assert cord.value_units == 50


def test_bundle_stock_rows_exist():
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    lantern = Shop.objects.get(club=club, name="The Rusty Lantern")
    parchment = Item.objects.get(club=club, name="Parchment")
    cord = Item.objects.get(club=club, name="Hempen cord")
    # Parchment bundle of 10 (unlimited)
    stock = ShopStock.objects.get(shop=lantern, item=parchment, bundle_units=10)
    assert stock.quantity is None
    # Hempen cord bundle of 50 (qty 4)
    stock = ShopStock.objects.get(shop=lantern, item=cord, bundle_units=50)
    assert stock.quantity == 4


def test_aria_holds_stacked_units():
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    aria = Character.objects.get(club=club, name="Aria Windrunner")
    parchment = Item.objects.get(club=club, name="Parchment")
    cord = Item.objects.get(club=club, name="Hempen cord")
    held = available_items(aria)
    assert held[parchment.pk] == 25
    assert held[cord.pk] == 40


def test_parchment_junk_mark_exists():
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    aria = Character.objects.get(club=club, name="Aria Windrunner")
    parchment = Item.objects.get(club=club, name="Parchment")
    junk = JunkMark.objects.get(character=aria, item=parchment)
    assert junk.quantity == 5


def test_item_note_exists():
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    aria = Character.objects.get(club=club, name="Aria Windrunner")
    rope = Item.objects.get(club=club, name="Rope")
    note = ItemNote.objects.get(character=aria, item=rope)
    assert "climbing" in note.text.lower()


def test_cartographer_quest_has_unit_requirement():
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    quest = Quest.objects.get(club=club, name="Maps for the Cartographer")
    parchment = Item.objects.get(club=club, name="Parchment")
    req = QuestRequirement.objects.get(quest=quest, item=parchment)
    assert req.quantity == 10


def test_pending_point_request_exists():
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    bob = Membership.objects.get(club=club, user__email="bob@example.com")
    req = DowntimePointRequest.objects.get(club=club, requested_by=bob, status="pending")
    assert req.points == 1
    assert "bakery" in req.note.lower()
    assert req.characters.filter(name="Borin Stonefist").exists()


def test_magic_option_exists():
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    template = StartingEquipmentTemplate.objects.get(club=club, name="2024 D&D Default")
    moonstone = Item.objects.get(club=club, name="Moonstone amulet")
    opt = MagicItemStartingOption.objects.get(template=template, item=moonstone)
    assert opt.max_per_character == 1


def test_pending_starting_request_exists():
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    tilda = Character.objects.get(club=club, name="Tilda Brightwater")
    req = StartingEquipmentRequest.objects.get(club=club, character=tilda, status="pending")
    assert req.quantity == 1
    # Linked message exists
    assert req.message is not None
    assert req.message.kind == Message.Kind.STARTING_REQUEST
    # Sent by the requesting player, as request_new does
    assert req.message.sender == tilda.owner


def test_demo_has_item_tags():
    """Demo club has the ten SRD tags and Longsword carries weapon/martial/sword/metal."""
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    tag_names = set(ItemTag.objects.filter(club=club).values_list("name", flat=True))
    assert {
        "weapon",
        "sword",
        "martial",
        "light",
        "metal",
        "armor",
        "medium",
        "heavy",
        "shield",
        "ammunition",
    }.issubset(tag_names)
    assert {
        "+1",
        "mithral",
        "warning",
        "cursed",
    }.issubset(tag_names)
    longsword = Item.objects.get(club=club, name="Longsword")
    assert set(longsword.tags.values_list("name", flat=True)) == {
        "weapon",
        "martial",
        "sword",
        "metal",
    }


def test_demo_magic_slots_and_request():
    """Aria has an uncommon slot in requested state with a pending request and
    linked inbox message; common slots stay open for the pick flow."""
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    aria = Character.objects.get(club=club, name="Aria Windrunner")
    wren = Character.objects.get(club=club, name="Wren Thistledown")

    aria_slots = MagicStartingSlot.objects.filter(character=aria)
    assert aria_slots.filter(rarity="common", state="open").exists()
    uncommon = aria_slots.get(rarity="uncommon")
    assert uncommon.state == "requested"
    req = MagicItemRequest.objects.get(slot=uncommon, status="pending")
    assert req.name == "Cloak of the Wandering Star"
    assert req.message is not None
    assert req.message.kind == Message.Kind.MAGIC_ITEM_REQUEST

    wren_slots = MagicStartingSlot.objects.filter(character=wren)
    assert wren_slots.filter(rarity="common", state="open").exists()


def test_demo_favorites_exist():
    """Aria favorites her Rope and The Rusty Lantern shop."""
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    aria = Character.objects.get(club=club, name="Aria Windrunner")
    rope = Item.objects.get(club=club, name="Rope")
    assert FavoriteItem.objects.filter(character=aria, item=rope).exists()
    rusty = Shop.objects.get(club=club, name="The Rusty Lantern")
    ct = ContentType.objects.get_for_model(Shop)
    assert FavoriteShop.objects.filter(character=aria, content_type=ct, object_id=rusty.pk).exists()


def test_demo_pending_proposals_exist():
    """Demo club has pending quest_create and rotation_create proposals."""
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    assert ProposedChange.objects.filter(club=club, kind="quest_create", status="pending").exists()
    assert ProposedChange.objects.filter(
        club=club, kind="rotation_create", status="pending"
    ).exists()


def test_site_feedback_exists():
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    alice = User.objects.get(email="alice@example.com")
    fb = SiteFeedback.objects.get(user=alice, club=club, kind="bug")
    assert "tooltip" in fb.body.lower()
    assert fb.page_url == "/c/demo/"
    assert fb.status == "open"


def test_whitelist_entry_exists():
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    entry = WhitelistEntry.objects.get(club=club, email="newplayer@example.com")
    assert entry.email == "newplayer@example.com"


def test_wren_is_level_up_ready():
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    wren = Character.objects.get(club=club, name="Wren Thistledown")
    assert wren.level == 2
    progress = xp_progress(wren)
    assert progress["xp_level"] == 3
    assert progress["level_up_ready"] is True


def test_borin_holds_one_wolf_pelt():
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    borin = Character.objects.get(club=club, name="Borin Stonefist")
    pelt = Item.objects.get(club=club, name="Wolf pelt")
    assert available_items(borin)[pelt.pk] == 1


def test_borin_quest_board_shows_one_of_three(client):
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    bob = User.objects.get(email="bob@example.com")
    borin = Character.objects.get(club=club, name="Borin Stonefist")
    membership = Membership.objects.get(user=bob, club=club)
    SelectedCharacter.objects.update_or_create(membership=membership, defaults={"character": borin})
    client.force_login(bob)
    response = client.get(reverse("quests:index", args=["demo"]))
    assert response.status_code == 200
    assert "1 of 3" in response.content.decode()


def test_second_seed_demo_adds_no_spare_pelt():
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    borin = Character.objects.get(club=club, name="Borin Stonefist")
    assert LedgerEntry.objects.filter(character=borin, note="Demo: a spare pelt").count() == 1
    call_command("seed_demo")
    assert LedgerEntry.objects.filter(character=borin, note="Demo: a spare pelt").count() == 1


def test_bundle_buy_smoke():
    """Smoke test: buy a bundle through shops.buying.buy."""
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    aria = Character.objects.get(club=club, name="Aria Windrunner")
    parchment = Item.objects.get(club=club, name="Parchment")
    lantern = Shop.objects.get(club=club, name="The Rusty Lantern")

    # Parchment bundle of 10 is unlimited; buy one bundle (10 sheets)
    stock = ShopStock.objects.get(shop=lantern, item=parchment, bundle_units=10)
    buy(aria, stock, quantity=1)  # raises on failure
    # Aria now has 35 sheets (25 + 10)
    assert available_items(aria)[parchment.pk] == 35


def test_demo_sessions_exist():
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    assert PlaySession.objects.filter(club=club, title="The Goblin Caves").exists()
    assert PlaySession.objects.filter(club=club, title="Ruins of Karth").exists()
    assert PlaySession.objects.filter(club=club, title="The Sunless Cellar").exists()
    assert PlaySession.objects.filter(club=club, title="The Whispering Caves").exists()


def test_demo_session_settings_and_token():
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    settings = SessionSettings.objects.get(club=club)
    assert settings.award_points == 1
    assert settings.feed_token != ""


def test_demo_rsvps_exist():
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    alice = Membership.objects.get(club=club, user__email="alice@example.com")
    bob = Membership.objects.get(club=club, user__email="bob@example.com")
    session = PlaySession.objects.get(club=club, title="The Sunless Cellar")
    alice_rsvp = PlayerRSVP.objects.get(session=session, member=alice)
    bob_rsvp = PlayerRSVP.objects.get(session=session, member=bob)
    assert alice_rsvp.answer == "yes"
    assert bob_rsvp.answer == "maybe"


def test_demo_attendance_and_awards():
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    session = PlaySession.objects.get(club=club, title="The Goblin Caves")
    aria = Character.objects.get(club=club, name="Aria Windrunner")
    borin = Character.objects.get(club=club, name="Borin Stonefist")
    assert SessionAttendance.objects.filter(session=session, character=aria).exists()
    assert SessionAttendance.objects.filter(session=session, character=borin).exists()
    assert SessionAward.objects.filter(session=session, character=aria).exists()
    assert SessionAward.objects.filter(session=session, character=borin).exists()


def test_demo_attendance_hint():
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    session = PlaySession.objects.get(club=club, title="The Sunless Cellar")
    wren = Character.objects.get(club=club, name="Wren Thistledown")
    assert AttendanceHint.objects.filter(session=session, character=wren).exists()


def test_demo_weighted_items():
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    for name in (
        "Rope",
        "Torch",
        "Longsword",
        "Healing potion",
        "Wolf pelt",
        "Moonstone amulet",
        "Parchment",
        "Hempen cord",
    ):
        item = Item.objects.get(club=club, name=name)
        assert item.weight_hundredth_lb is not None, f"{name} has no weight"


def test_demo_club_weight_settings():
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    settings = ClubWeightSettings.objects.get(club=club)
    assert settings.count_coin_weight is True


def test_demo_borin_capacity_override():
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    borin = Character.objects.get(club=club, name="Borin Stonefist")
    assert borin.carrying_capacity_lb == 300


def test_demo_dead_and_archived_characters():
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    garrick = Character.objects.get(club=club, name="Garrick Ashdown")
    pip = Character.objects.get(club=club, name="Pip Quickfoot")
    assert garrick.is_dead
    assert garrick.died_on is not None
    assert pip.is_archived
    assert pip.archived_at is not None


def test_demo_player_items():
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    aria = Character.objects.get(club=club, name="Aria Windrunner")
    wren = Character.objects.get(club=club, name="Wren Thistledown")
    borin = Character.objects.get(club=club, name="Borin Stonefist")
    assert PlayerItem.objects.filter(character=aria, name="Grandmother's locket").exists()
    assert PlayerItem.objects.filter(character=wren, name="Lockpicks").exists()
    # Borin has two lockpicks (same name_key as Wren's, grouped for merge)
    assert PlayerItem.objects.filter(character=borin, name="lockpicks").exists()
    assert PlayerItem.objects.filter(character=borin, name="Whetstone").exists()


def test_demo_player_notice():
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    alice = Membership.objects.get(club=club, user__email="alice@example.com")
    assert PlayerNotice.objects.filter(membership=alice, kind="item_promoted").exists()


def test_demo_club_mail_settings():
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    settings = ClubMailSettings.objects.get(club=club)
    assert settings.contact_email == "gm@example.com"


def test_second_seed_demo_adds_no_session_rows():
    """A second run adds no SessionAward, PlayerItemChange, CharacterStatusChange or point rows."""
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    session = PlaySession.objects.get(club=club, title="The Goblin Caves")
    aria = Character.objects.get(club=club, name="Aria Windrunner")

    award_count = SessionAward.objects.filter(session=session, character=aria).count()
    change_count = PlayerItemChange.objects.filter(club=club).count()
    status_count = CharacterStatusChange.objects.filter(character__club=club).count()

    call_command("seed_demo")

    assert SessionAward.objects.filter(session=session, character=aria).count() == award_count
    assert PlayerItemChange.objects.filter(club=club).count() == change_count
    assert CharacterStatusChange.objects.filter(character__club=club).count() == status_count
    # No duplicate attendance rows
    assert SessionAttendance.objects.filter(session=session, character=aria).count() == 1


def test_demo_proposed_changes_exist():
    """Demo club has proposed changes of each kind with expected statuses."""
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    changes = ProposedChange.objects.filter(club=club)
    # Count by kind and status
    kind_status = {}
    for c in changes:
        key = (c.kind, c.status)
        kind_status[key] = kind_status.get(key, 0) + 1
    # Expect: item_create(pending)=1, item_update(pending)=1, item_retire(rejected)=1,
    # downtime_action_create(pending)=1, shop_stock_update(pending)=1,
    # feature_request(approved)=1, shop_create(pending)=2 (one standalone, one in bundle),
    # item_create(pending)=1 (in bundle), shop_stock_update(pending)=1 (in bundle),
    # bundle(pending)=1
    assert kind_status.get(("item_create", "pending"), 0) >= 1
    assert kind_status.get(("item_update", "pending"), 0) >= 1
    assert kind_status.get(("item_retire", "rejected"), 0) == 1
    assert kind_status.get(("downtime_action_create", "pending"), 0) >= 1
    assert kind_status.get(("shop_stock_update", "pending"), 0) >= 1
    assert kind_status.get(("feature_request", "approved"), 0) == 1
    assert kind_status.get(("shop_create", "pending"), 0) >= 2
    assert kind_status.get(("bundle", "pending"), 0) == 1
    # Bundle has children
    bundle = ProposedChange.objects.filter(club=club, kind="bundle").first()
    assert bundle is not None
    assert bundle.children.count() == 3  # item_create, shop_create, shop_stock_update


def test_demo_shop_create_adopts_keyless_row():
    """A main-seeded shop_create row with an empty idempotency key must be adopted,
    not duplicated, on re-seed."""
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    # Count before blanking the key
    before_count = ProposedChange.objects.filter(club=club, kind="shop_create").count()
    # Blank the key on one shop_create row (simulating a main-seeded DB)
    shop_create = ProposedChange.objects.filter(club=club, kind="shop_create").first()
    shop_create.idempotency_key = ""
    shop_create.save()
    call_command("seed_demo")
    after_count = ProposedChange.objects.filter(club=club, kind="shop_create").count()
    assert after_count == before_count


def test_gm_can_open_review_page(client):
    """GM can open the proposed changes review page."""
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    gm = User.objects.get(email="gm@example.com")
    client.force_login(gm)
    response = client.get(reverse("agent_access:changes", args=[club.slug]))
    assert response.status_code == 200
    # Should see the proposed changes list
    content = response.content.decode()
    assert "Proposed changes" in content
    assert "Lantern of Warding" in content


def test_torches_for_the_watch_quest():
    """Torches for the Watch quest is limited and ready for Aria."""
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    quest = Quest.objects.get(club=club, name="Torches for the Watch")
    assert quest.max_completions == 3
    assert quest.max_per_character == 1
    # Aria holds 5 torches (from seed)
    aria = Character.objects.get(club=club, name="Aria Windrunner")
    torch = Item.objects.get(club=club, name="Torch")

    held = available_items(aria)
    assert held[torch.pk] >= 4
    # Status should be live
    assert quest.status_on(timezone.localdate()) == "live"


def test_ended_and_upcoming_quests():
    """Ended and upcoming quests have correct status badges."""
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")

    today = timezone.localdate()
    ended = Quest.objects.get(club=club, name="Rats in the Cellar")
    upcoming = Quest.objects.get(club=club, name="Midwinter Lanterns")
    assert ended.status_on(today) == "ended"
    assert upcoming.status_on(today) == "upcoming"
    assert ended.end_date is not None
    assert (today - ended.end_date).days == 5
    assert (upcoming.start_date - today).days == 10


def test_bob_has_generic_notice():
    """Bob has a GENERIC PlayerNotice about a wolf pelt award."""
    call_command("seed_demo")
    club = Club.objects.get(slug="demo")
    bob = Membership.objects.get(club=club, user__email="bob@example.com")
    notice = PlayerNotice.objects.get(
        membership=bob, kind=PlayerNotice.Kind.GENERIC, text__contains="Wolf pelt"
    )
    assert "Borin Stonefist" in notice.text
    assert "Wolf pelt" in notice.text
    assert notice.character is not None
    assert notice.character.name == "Borin Stonefist"


@pytest.mark.story("U738")
@pytest.mark.django_db
def test_borin_holds_an_enchanted_longsword():
    from shops.disenchant import removable_rows

    call_command("seed_demo")
    borin = Character.objects.get(name="Borin Stonefist")
    item = Item.objects.get(name="Longsword +1")
    assert item.base_item.name == "Longsword"
    assert item.enchantment.name_pattern == "{base} +1"
    assert available_items(borin)[item.pk] == 1
    caravan = Shop.objects.filter(club=item.club).first()
    rows = [r for r in removable_rows(borin, caravan) if r.item.pk == item.pk]
    assert rows


@pytest.mark.story("U738")
@pytest.mark.django_db
def test_dana_is_a_deactivated_member():
    call_command("seed_demo")
    membership = Membership.objects.get(user__email="dana@example.com")
    assert membership.deactivated_at is not None
    assert membership.deactivated_reason == Membership.Reason.LEFT
    assert membership.deactivated_note
    assert not membership.is_club_admin
    assert not membership.is_game_master
    assert membership not in Membership.objects.current()


@pytest.mark.story("U738")
@pytest.mark.django_db
def test_faded_guild_token_is_retired_and_unused():
    call_command("seed_demo")
    token = Item.objects.get(name="Faded guild token")
    assert token.retired
    assert not ShopStock.objects.filter(item=token).exists()
    assert not QuestRequirement.objects.filter(item=token).exists()
    assert not QuestReward.objects.filter(item=token).exists()
    assert not StartingEquipmentClassLine.objects.filter(item=token).exists()
    assert not StartingEquipmentBackgroundLine.objects.filter(item=token).exists()
    wren = Character.objects.get(name="Wren Thistledown")
    assert available_items(wren)[token.pk] == 1


@pytest.mark.story("U738")
@pytest.mark.django_db
def test_second_seed_demo_keeps_new_rows_single():
    call_command("seed_demo")
    dana = Membership.objects.get(user__email="dana@example.com")
    stamp = dana.deactivated_at
    call_command("seed_demo")
    assert Item.objects.filter(name="Longsword +1").count() == 1
    for note in ("Demo: an enchanted blade", "Demo: an old guild token"):
        assert LedgerEntry.objects.filter(note=note).count() == 1
    dana.refresh_from_db()
    assert dana.deactivated_at == stamp
    assert Item.objects.get(name="Faded guild token").retired


@pytest.mark.story("U738")
@pytest.mark.django_db
def test_no_deactivated_member_in_demo_mode(settings):
    settings.DEMO_MODE = True
    call_command("seed_demo")
    assert not User.objects.filter(email="dana@example.com").exists()


def _row_counts():
    from accounts.models import ClubInviteLink, NavPin
    from character_ac.models import AcChange, WornItem
    from character_build.models import HitPointLevel, NumberAdjustment, ProficiencyMark
    from downtime.models import DowntimeAction, SavingGoal
    from goals.models import GoalReward
    from play_sessions.models import SessionRsvpAward, SessionTable, TableUpdate
    from play_tracker.models import PlayCopy
    from player_characters.models import CharacterAddedClass
    from shops.models import ShopBuyEntry, ShopBuyTagEntry, ShopEnchantment
    from spells.models import SpellSwapOffer

    return [
        m.objects.count()
        for m in (
            NavPin,
            AcChange,
            WornItem,
            NumberAdjustment,
            ProficiencyMark,
            CharacterAddedClass,
            ShopBuyEntry,
            ShopBuyTagEntry,
            ShopEnchantment,
            LedgerEntry,
            PlayCopy,
            TableUpdate,
            SessionTable,
            HitPointLevel,
            SavingGoal,
            ClubInviteLink,
            SessionRsvpAward,
            SpellSwapOffer,
            GoalReward,
            PlaySession,
            DowntimeAction,
        )
    ]


def test_demo_armor_numbers_and_srd_marks():
    call_command("seed_demo")
    chain = Item.objects.get(club__slug="demo", name="Chain Mail")
    shield = Item.objects.get(club__slug="demo", name="Shield")
    assert (chain.armor_base_ac, chain.armor_dex) == (16, "none")
    assert shield.ac_bonus == 2
    for name in ("Rope", "Torch", "Longsword"):
        assert Item.objects.get(club__slug="demo", name=name).is_srd


def test_demo_borin_works_out_ac():
    from character_ac import method, worn
    from character_build.numbers import sheet_numbers

    call_command("seed_demo")
    borin = Character.objects.get(club__slug="demo", name="Borin Stonefist")
    state = worn.worn_state(borin)
    assert method.current(borin) == "worked"
    assert {m.role for m in state.marks} == {"armor", "shield"}
    assert sheet_numbers(borin, worn=state)[("ac", "")].total == 18


def test_demo_wren_is_multiclass_with_history():
    from player_characters.models import CharacterAddedClass

    call_command("seed_demo")
    wren = Character.objects.get(club__slug="demo", name="Wren Thistledown")
    added = CharacterAddedClass.objects.get(character=wren)
    assert (added.character_class.name, added.levels) == ("Fighter", 1)


def test_demo_shop_buy_list_enchantments_and_lines():
    from shops.models import ShopBuyEntry, ShopBuyTagEntry, ShopEnchantment

    call_command("seed_demo")
    caravan = Shop.objects.get(club__slug="demo", name="Wandering Caravan")
    assert caravan.buy_mode == "whitelist"
    assert ShopBuyEntry.objects.filter(shop=caravan, buy_percent=60).count() == 1
    assert ShopBuyEntry.objects.filter(shop=caravan, item__name="Torch").exists()
    assert ShopBuyTagEntry.objects.filter(shop=caravan, buy_percent=40).count() == 1
    patterns = set(
        ShopEnchantment.objects.filter(shop=caravan).values_list(
            "enchantment__name_pattern", flat=True
        )
    )
    assert patterns == {"{base} +1", "{base} of Warning"}
    lantern = Shop.objects.get(club__slug="demo", name="The Rusty Lantern")
    assert "{keeper}" in lantern.lines_first
    assert lantern.lines_return


def test_demo_gm_pins_adjustment_mark_and_species():
    from accounts.demo import GM_PINS
    from accounts.models import NavPin
    from character_build.models import NumberAdjustment, ProficiencyMark

    call_command("seed_demo")
    gm = Membership.objects.get(club__slug="demo", user__email="gm@example.com")
    assert list(NavPin.objects.filter(membership=gm).values_list("url_name", flat=True)) == GM_PINS
    assert NumberAdjustment.objects.get(character__name="Aria Windrunner").amount == 1
    assert ProficiencyMark.objects.filter(character__name="Tilda Brightwater").count() == 1
    unlinked = Character.objects.filter(club__slug="demo", species_option__isnull=True)
    assert list(unlinked.values_list("name", flat=True)) == ["Tilda Brightwater"]


def test_seed_demo_twice_keeps_new_rows():
    call_command("seed_demo")
    first = _row_counts()
    assert all(first)
    call_command("seed_demo")
    assert _row_counts() == first


def test_demo_tilda_has_one_play_copy():
    from play_tracker.models import PlayCopy

    call_command("seed_demo")
    tilda = Character.objects.get(club__slug="demo", name="Tilda Brightwater")
    copy = PlayCopy.objects.get(character=tilda)
    assert copy.notes == "Owe Brother Aldous two candles."
    assert copy.conditions == ["Blessed"]


def test_demo_guest_table_has_pending_update_for_aria():
    from play_sessions.models import SessionTable, TableUpdate

    call_command("seed_demo")
    table = SessionTable.objects.get(session__title="The Goblin Caves", name="East ford")
    aria = Character.objects.get(club__slug="demo", name="Aria Windrunner")
    assert table.gm.email == "bob@example.com"
    assert table.gm_is_guest
    update = TableUpdate.objects.get(table=table)
    assert update.source == TableUpdate.Source.GUEST
    assert update.status == TableUpdate.Status.PENDING
    assert update.payload["played"] == [aria.pk]
    assert SessionAttendance.objects.get(session=table.session, character=aria).table == table


def test_demo_wren_has_hit_points_from_levels_and_a_saving_goal():
    from character_build import hit_points
    from character_build.models import HitPointLevel
    from downtime.models import SavingGoal

    call_command("seed_demo")
    wren = Character.objects.get(club__slug="demo", name="Wren Thistledown")
    assert wren.max_hp is None
    assert not hit_points.has_hand_number(wren)
    assert HitPointLevel.objects.filter(character=wren, method="fixed").exists()
    assert SavingGoal.objects.get(character=wren).action.name == "Explore the old watchtower"


def test_demo_pip_holds_unworn_armor():
    from character_ac.unworn import unworn_gear

    call_command("seed_demo")
    pip = Character.objects.get(club__slug="demo", name="Pip Quickfoot")
    assert unworn_gear(pip).armor.name == "Leather Armor"


def test_demo_has_a_handled_message_with_a_reply():
    call_command("seed_demo")
    msg = Message.objects.get(body="Can Tilda buy holy water in town?")
    assert msg.status == Message.Status.HANDLED
    assert msg.reply.startswith("Yes.")
    assert msg.replied_by.email == "gm@example.com"


def test_demo_has_an_auto_approve_invite_link():
    from accounts.models import ClubInviteLink

    call_command("seed_demo")
    assert ClubInviteLink.objects.get(label="Friends of the table").auto_approve


def test_demo_rsvp_points_paid_for_next_session():
    from downtime.services import balance
    from play_sessions.models import SessionRsvpAward

    call_command("seed_demo")
    awards = SessionRsvpAward.objects.filter(session__title="The Sunless Cellar")
    assert awards.exists()
    aria = Character.objects.get(club__slug="demo", name="Aria Windrunner")
    assert awards.filter(character=aria).exists()
    assert balance(aria) >= 3


def test_demo_has_canceled_session_with_reason():
    call_command("seed_demo")
    session = PlaySession.objects.get(club__slug="demo", title="The Frozen Ford")
    assert session.cancelled
    assert session.cancel_reason


def test_demo_has_action_with_weekly_limit():
    from downtime.models import DowntimeAction

    call_command("seed_demo")
    action = DowntimeAction.objects.get(club__slug="demo", name="Stand a night watch")
    assert action.per_week_limit == 1


def test_demo_goal_has_planned_action_reward():
    from goals.models import GoalReward

    call_command("seed_demo")
    reward = GoalReward.objects.get(goal__name="Stock the watch-house for winter")
    assert reward.opened_at is None
    assert reward.planned_at is not None
    assert reward.downtime_action.held_by_goal


def test_demo_tilda_has_open_cantrip_swap_offer():
    from spells.models import SpellSwapOffer

    call_command("seed_demo")
    offer = SpellSwapOffer.objects.get(character__name="Tilda Brightwater")
    assert (offer.state, offer.pool) == ("open", "cantrip")


def _seed_demo_club():
    call_command("seed_demo")
    return Club.objects.get(slug="demo")


@pytest.mark.story("U2415")
def test_demo_borin_is_described_and_paid_once():
    club = _seed_demo_club()
    borin = Character.objects.get(club=club, name="Borin Stonefist")
    aria = Character.objects.get(club=club, name="Aria Windrunner")
    assert borin.physical_description and borin.height_in and borin.ideals
    assert borin.appearance_bonus_given and borin.personality_bonus_given
    assert aria.physical_description and not aria.height_in
    assert not aria.appearance_bonus_given


@pytest.mark.story("U2437")
def test_demo_guest_gm_cleared_points_and_join_sheet_seed_once():
    from accounts.models import ClubPosterSettings
    from downtime.models import ClearedHeldPoints
    from play_sessions.models import SessionGuestGM

    club = _seed_demo_club()
    guest = SessionGuestGM.objects.get(session__club=club)
    assert guest.session.title == "The Sunless Cellar"
    assert guest.membership.user.email == "bob@example.com"
    cleared = ClearedHeldPoints.objects.get(club=club)
    assert cleared.character.name == "Borin Stonefist" and cleared.points == 1
    assert ClubPosterSettings.objects.get(club=club).tagline
    before = [
        m.objects.count()
        for m in (SessionGuestGM, ClearedHeldPoints, ClubPosterSettings, LedgerEntry)
    ]
    from downtime.models import DowntimePointEntry as PointEntry

    points = PointEntry.objects.count()
    call_command("seed_demo")
    after = [
        m.objects.count()
        for m in (SessionGuestGM, ClearedHeldPoints, ClubPosterSettings, LedgerEntry)
    ]
    assert after == before
    assert PointEntry.objects.count() == points


@pytest.mark.story("U708")
def test_demo_borin_picks_subclass_and_parcel_and_wrapup_have_places():
    from character_build.models import CharacterChoice
    from ledger.models import LootParcel
    from map.models import LocationCredit
    from play_sessions.models import SessionWrapup

    club = _seed_demo_club()
    assert CharacterChoice.objects.filter(character__name="Borin Stonefist").count() == 2
    assert LootParcel.objects.get(club=club, name="Wolf den spoils").location.name == "Wolf Den"
    assert TileVisit.objects.filter(map__club=club, q=0, r=1).exists()
    assert LocationCredit.objects.filter(location__tile__map__club=club).exists()
    assert SessionWrapup.objects.filter(session__club=club).exists()


def test_demo_has_map_and_loot_proposals():
    call_command("seed_demo")
    pending = ProposedChange.objects.filter(status="pending")
    parcel = pending.get(kind="parcel_create")
    assert parcel.payload["name"] == "Shrine offering"
    assert pending.get(kind="location_create").payload["name"] == "Fisher's Hut"
    assert len(pending.get(kind="tile_visits").payload["character_ids"]) == 2


def test_demo_member_without_a_character_sees_the_welcome_card(client, capsys):
    call_command("seed_demo")
    cara = Membership.objects.get(club__slug="demo", user__email="cara@example.com")
    assert not Character.objects.filter(owner=cara).exists()
    assert client.login(username="cara@example.com", password=_printed_password(capsys))
    assert b"The Sunless Cellar" in client.get("/c/demo/", follow=True).content


def test_demo_has_an_upcoming_downtime_action():
    from downtime.models import DowntimeAction

    call_command("seed_demo")
    action = DowntimeAction.objects.get(club__slug="demo", name="Help with the harvest")
    assert action.start_date > timezone.localdate()


def test_demo_has_a_sent_back_table_update():
    from play_sessions.models import TableUpdate

    call_command("seed_demo")
    update = TableUpdate.objects.get(table__name="West ridge")
    assert update.status == TableUpdate.Status.RETURNED
    assert update.proposed_by.email == "bob@example.com"
    assert update.note
    # Bob's East ford update stays pending.
    assert TableUpdate.objects.get(table__name="East ford").status == TableUpdate.Status.PENDING


def test_demo_new_rows_are_not_added_twice():
    from downtime.models import DowntimeAction
    from play_sessions.models import TableUpdate

    def counts():
        return (
            ProposedChange.objects.filter(
                kind__in=["parcel_create", "location_create", "tile_visits"]
            ).count(),
            Membership.objects.filter(user__email="cara@example.com").count(),
            DowntimeAction.objects.filter(name="Help with the harvest").count(),
            TableUpdate.objects.filter(table__name="West ridge").count(),
        )

    call_command("seed_demo")
    assert counts() == (3, 1, 1, 1)
    call_command("seed_demo")
    assert counts() == (3, 1, 1, 1)

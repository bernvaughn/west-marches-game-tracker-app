"""The page list for the screenshot tool and its smoke test.

This module has no Playwright import. It needs Django to be set up.
Each `Page` names a demo role, a URL and an optional browser action.
"""

from __future__ import annotations

import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from types import SimpleNamespace

from django.urls import reverse

ROLES = {
    "anon": None,
    "site_admin": "admin@example.com",
    "gm": "gm@example.com",
    "alice": "alice@example.com",
    "bob": "bob@example.com",
    # Created by `extra_fixtures()`, not `seed_demo`.
    "gm_only": "gm-only@example.com",  # game master, not club admin
    "club_admin": "clubadmin@example.com",  # club admin, not game master
    "joiner": "joiner@example.com",  # asked to join through the invite link; waiting
    "joiner_new": "joiner-new@example.com",  # same, but has not confirmed the email yet
}
# Actions that act on the page itself, not on a modal. They need no modal selector.
PAGE_ACTIONS = {"menu_open", "search_open", "filter_open"}
SEARCH_QUERY = "Ar"
BOTH = (1280, 390)
# Click targets for the modal actions. `screenshots._act` reads this; it has no Playwright import.
MODAL_SELECTORS = {
    "buy_modal": "a[data-app-modal]",
    "tile_modal": "svg a[data-app-modal]",
    "grant_modal": 'a[data-app-modal][href*="/give/coins/"]',
    "sell_modal": 'a[data-app-modal][hx-get*="/sell/"]',
    "quests-create-modal": 'a[data-app-modal][href*="/quests/manage/new/"]',
    "sell_junk_modal": 'a[data-app-modal][href*="/sell-junk/"]',
    "junk_modal": 'a[data-app-modal][href*="/junk/"]',
    "note_modal": 'a[data-app-modal][href*="/note/"]',
    "archive_modal": 'a[data-app-modal][hx-get*="/archive/"]',
    "xp_adjust_modal": 'a[data-app-modal][hx-get*="/xp/adjust/"]',
    "unarchive_modal": 'a[data-app-modal][hx-get*="/unarchive/"]',
    "consume_modal": 'a[data-app-modal][href*="/consume/"]',
    "stall_buy_modal": 'a[data-app-modal][href*="/stall/"]',
    "give_items_modal": 'a[data-app-modal][href*="/give/items/"]',
    "promote_modal": 'a[data-app-modal][href*="/promote/"]',
    "status_modal": 'a[data-app-modal][href*="/status/"]',
    "where_to_buy_modal": 'a[data-app-modal][href*="/where-to-buy/"]',
    "details_modal": 'a[data-app-modal][hx-get*="/details-modal/"]',
    "agenda_add_modal": "a.agenda-plus[data-app-modal]",
    "print_session_pack_modal": 'a[data-app-modal][hx-get*="print-session-pack-modal/"]',
    "roles_modal": 'a[data-app-modal][href*="/roles/"]',
    "reward_decline_modal": 'a[data-app-modal][href*="/rewards/requests/"]',
}
# Some triggers sit in a closed dropdown. `screenshots._act` clicks the opener first.
_MORE_MENU = 'button.dropdown-toggle[aria-label="More"]'
_ROW_MENU = "button.wm-row-menu-toggle"
_GIVE_MENU = "button.wm-inbox-give-toggle"
MODAL_OPENERS = {
    "grant_modal": _GIVE_MENU,
    "give_items_modal": _GIVE_MENU,
    "archive_modal": _MORE_MENU,
    "unarchive_modal": _MORE_MENU,
    "junk_modal": _ROW_MENU,
    "note_modal": _ROW_MENU,
    "consume_modal": _ROW_MENU,
}
MODAL_ACTIONS = set(MODAL_SELECTORS)


@dataclass(frozen=True)
class Page:
    name: str
    role: str
    url: Callable[[SimpleNamespace], str]
    action: str | None = None
    widths: tuple[int, ...] = BOTH
    # Widths for `--audit` and `--widths`. None means every chosen width.
    audit_widths: tuple[int, ...] | None = None
    # For modal actions: the fragment URL that the smoke test fetches with HX-Request.
    modal_url: Callable[[SimpleNamespace], str] | None = None


def _role_users(club, password=None):
    """A game master who is not a club admin, and a club admin who is not a game master."""
    from accounts.demo import _user
    from accounts.models import Membership

    if password is None:
        password = secrets.token_urlsafe(16)
    for email, name, gm, admin in (
        ("gm-only@example.com", "Gale the Game Master", True, False),
        ("clubadmin@example.com", "Cleo the Club Admin", False, True),
    ):
        Membership.objects.get_or_create(
            user=_user(email, name, password),
            club=club,
            defaults={"is_game_master": gm, "is_club_admin": admin},
        )


def _junk(aria):
    """Aria sets aside one of her five torches, so the sell-junk page has a row."""
    from items.models import Item
    from player_characters.models import JunkMark

    torch = Item.objects.filter(club=aria.club, name="Torch").first()
    if torch:
        JunkMark.objects.get_or_create(character=aria, item=torch, defaults={"quantity": 1})


def _borin_starting_items_done(club):
    """Borin's stall lists nothing while his starting equipment is unclaimed (404)."""
    from django.utils import timezone

    from accounts.models import User
    from player_characters.models import Character

    borin = Character.objects.filter(club=club, name="Borin Stonefist").first()
    if borin is not None and not borin.starting_items_marked_done_at:
        borin.starting_items_marked_done_by = User.objects.get(email="gm@example.com")
        borin.starting_items_marked_done_at = timezone.now()
        borin.save(update_fields=["starting_items_marked_done_by", "starting_items_marked_done_at"])


def _point_request(club, aria):
    from accounts.models import Membership
    from downtime.models import DowntimePointRequest

    alice = Membership.objects.get(user__email="alice@example.com", club=club)
    note = "We cleared the goblin cave together."
    if not DowntimePointRequest.objects.filter(club=club, note=note).exists():
        request = DowntimePointRequest.objects.create(
            club=club, requested_by=alice, points=2, note=note
        )
        request.characters.add(aria)


def _downtime_result(aria):
    """A past bakery result. Made directly, so Aria's points and ledger stay as seeded."""
    from downtime.models import DowntimeAction, DowntimeResult

    action = DowntimeAction.objects.filter(club=aria.club, name="Work at a bakery").first()
    entry = action.plain_entries().first() if action else None
    if entry:
        DowntimeResult.objects.get_or_create(
            character=aria, action=action, defaults={"entry": entry}
        )


def _player_written_items(club, aria):
    """Open player-written items so the review page and promote modal have content."""
    from player_items.models import PlayerItem

    for name, quantity in (("Moonberry Tart", 2), ("Iron Ration", 1)):
        PlayerItem.objects.get_or_create(
            club=club,
            character=aria,
            name=name,
            defaults={"quantity": quantity},
        )


def _pets(aria):
    """Give Aria some pets for the corral screenshots."""
    from pets.models import Pet

    # Deactivate any existing active owned pet first
    Pet.objects.filter(character=aria, is_active=True, status="owned").update(is_active=False)

    # Use update_or_create to ensure the pet has the correct attributes
    Pet.objects.update_or_create(
        character=aria,
        name="Nibbles",
        defaults={"kind": "cat", "symbol": "🐱", "is_active": True, "status": "owned"},
    )
    Pet.objects.update_or_create(
        character=aria,
        name="Mittens",
        defaults={
            "kind": "dog",
            "symbol": "🐶",
            "is_active": False,
            "status": "owned",
            "shown_to_others": True,
        },
    )
    Pet.objects.update_or_create(
        character=aria,
        name="Tigger",
        defaults={"kind": "tiger", "symbol": "🐯", "is_active": False, "status": "owned"},
    )


def _play_session(club):
    """A game night next week."""
    from datetime import timedelta

    from django.utils import timezone

    from play_sessions.models import PlaySession

    PlaySession.objects.get_or_create(
        club=club,
        title="Return to the Wolf Den",
        defaults={
            "starts_at": timezone.now() + timedelta(days=7),
            "ends_at": timezone.now() + timedelta(days=7, hours=3),
            "location": "The back room of The Rusty Lantern",
            "notes": "Bring torches. We meet at the gate.",
        },
    )
    # Later nights fill the upcoming-sessions list; one is cancelled to show the muted row.
    for days, title, cancelled in (
        (10, "Moot at the Standing Stones", True),
        (14, "The Sunken Bell", False),
    ):
        PlaySession.objects.get_or_create(
            club=club,
            title=title,
            defaults={
                "starts_at": timezone.now() + timedelta(days=days),
                "ends_at": timezone.now() + timedelta(days=days, hours=3),
                "cancelled": cancelled,
            },
        )


def _invites(club, password):
    """An invite link and two people who asked to join through it."""
    from datetime import timedelta

    from django.utils import timezone

    from accounts import invites
    from accounts.demo import _user
    from accounts.models import ClubInviteLink, User

    link, _ = ClubInviteLink.objects.get_or_create(
        club=club,
        label="Tavern notice board",
        defaults={
            "expires_at": timezone.now() + timedelta(days=30),
            "created_by": User.objects.get(email="gm@example.com"),
        },
    )
    for email, name in (
        ("joiner@example.com", "Jun the Joiner"),
        ("joiner-new@example.com", "Nell the Newcomer"),
    ):
        user = _user(email, name, password)
        if email == "joiner-new@example.com" and user.email_unconfirmed_since is None:
            user.email_unconfirmed_since = timezone.now()
            user.save(update_fields=["email_unconfirmed_since"])
        invites.request_to_join(link, user)


def _goal(club):
    """A club goal with coin, item and gift progress."""
    from goals.giving import give
    from goals.models import ClubGoal, GoalItemNeed
    from items.models import Item
    from player_characters.models import Character

    goal, _ = ClubGoal.objects.get_or_create(
        club=club,
        name="Rebuild the old bridge",
        defaults={
            "description": "The north bridge fell in the spring floods.",
            "coins_needed": 500,
        },
    )
    GoalItemNeed.objects.get_or_create(
        goal=goal, item=Item.objects.get(club=club, name="Torch"), defaults={"quantity": 10}
    )
    borin = Character.objects.get(club=club, name="Borin Stonefist")
    if not goal.gifts.exists():
        give(goal, borin, coins=100, by=borin.owner.user)


def _parcel(club):
    """A loot parcel and a pending proposal for the GM review page."""
    from agent_access.models import ProposedChange
    from agent_access.services.changes import propose
    from items.models import Item
    from ledger.models import LootParcel, LootParcelLine

    connection = ProposedChange.objects.get(club=club, idempotency_key="demo-bundle").connection
    propose(
        connection,
        "parcel_create",
        {"name": "Silver mine chest", "coins": 125},
        idempotency_key="demo-gm-parcel-review",
    )
    parcel, _ = LootParcel.objects.get_or_create(
        club=club, name="Goblin cave haul", defaults={"coins": 75}
    )
    for item in Item.objects.filter(club=club).order_by("name")[:2]:
        LootParcelLine.objects.get_or_create(parcel=parcel, item=item, defaults={"quantity": 2})


def _guest_wrapup(club, aria):
    """An open guest table for Bob and a pending location for the GM to review."""
    from django.utils import timezone

    from ledger.models import LootParcel
    from map.models import Location
    from play_sessions.models import PlaySession, SessionAttendance, SessionTable, TableUpdate

    den = Location.objects.for_club(club).get(name="Wolf Den")
    LootParcel.objects.get_or_create(
        club=club, name="Wolf den cache", defaults={"location": den, "kind": "shared", "coins": 100}
    )
    pending = TableUpdate.objects.get(
        table__session__club=club,
        status=TableUpdate.Status.PENDING,
        source=TableUpdate.Source.GUEST,
    )
    if "locations" not in pending.payload:
        pending.payload.update(locations=[den.pk], credit_kind="explored")
        pending.save(update_fields=["payload"])
    session, _ = PlaySession.objects.get_or_create(
        club=club, title="Tracks in the snow", defaults={"starts_at": timezone.now()}
    )
    table, _ = SessionTable.objects.get_or_create(
        session=session, gm=pending.table.gm, defaults={"gm_is_guest": True, "name": "Forest"}
    )
    SessionAttendance.objects.get_or_create(
        session=session, character=aria, defaults={"played": True, "table": table}
    )


def _starting_reveal(club):
    """Wren claims her starting gear, so the reveal page has something to show."""
    from accounts.models import User
    from player_characters.models import Character
    from starting_equipment.magic import active_template
    from starting_equipment.services import claim_starting_equipment

    wren = Character.objects.get(club=club, name="Wren Thistledown")
    if not wren.starting_equipment_claimed:
        gm = User.objects.get(email="gm@example.com")
        claim_starting_equipment(wren, active_template(club), gm)


def _play_copy(aria, alice):
    """Start one play copy for Aria. A second call would raise `CapReached`."""
    from play_tracker.models import PlayCopy
    from play_tracker.start import start_play_copy

    if not PlayCopy.objects.filter(character=aria).exists():
        start_play_copy(aria, by=alice)


def _wrapup(club):
    """Wrap up a past session, so its page shows what each character got."""
    from django.db import transaction

    from accounts.models import User
    from items.models import Item
    from ledger.services import Line
    from play_sessions.models import PlaySession
    from play_sessions.wrapup import WrapupData, save_wrapup
    from player_characters.models import Character

    session = PlaySession.objects.get(club=club, title="Ruins of Karth")
    if session.wrapups.filter(undone_at__isnull=True).exists():
        return
    wren = Character.objects.get(club=club, name="Wren Thistledown")
    borin = Character.objects.get(club=club, name="Borin Stonefist")
    data = WrapupData(
        played={wren: True, borin: True},
        recap="The party cleared the ruins.",
        loot={
            wren: [Line(coins=40)],
            borin: [Line(item=Item.objects.get(club=club, name="Torch"), quantity=2)],
        },
        xp={wren: 50, borin: 50},
        points={wren: 1, borin: 1},
    )
    with transaction.atomic():
        save_wrapup(session, User.objects.get(email="gm@example.com"), data)


def extra_fixtures(password=None):
    """Add objects that `seed_demo` lacks. Safe to run twice.

    Each helper is a `get_or_create`, so a second run changes nothing.
    """
    from django.utils import timezone

    from accounts.models import Club, Membership
    from character_options.models import CharacterClass, OptionFeature
    from newsletter.access import get_or_create_draft
    from newsletter.document import freeze
    from newsletter.models import NewsletterIssue
    from play_sessions.models import PlaySession
    from player_characters.models import Character
    from spells.models import FeatureSpell, Spell

    club = Club.objects.get(slug="demo")
    OptionFeature.objects.get_or_create(
        club=club,
        character_class=CharacterClass.objects.get(club=club, name="Fighter"),
        name="Melee Weapon Mastery",
        edition="2024",
        defaults={
            "choice_kind": "mastery",
            "choice_count_kind": "table",
            "choice_from": ["simple_melee", "martial_melee"],
            "level_table": {
                "columns": ["Masteries"],
                "rows": [{"level": 1, "values": ["3"]}, {"level": 4, "values": ["4"]}],
            },
        },
    )
    feature = OptionFeature.objects.get(
        club=club, subclass__name="Draconic Bloodline", name="Dragon Ancestor", edition="2014"
    )
    spell, _ = Spell.objects.get_or_create(
        club=club, name="Draconic Spark", edition="2014", defaults={"level": 0}
    )
    FeatureSpell.objects.get_or_create(
        feature=feature, spell=spell, defaults={"level": feature.level}
    )
    ancestry = OptionFeature.objects.get(
        club=club, species__name="Dragonborn", name="Draconic Ancestry", edition="2024"
    )
    ancestry_spell, _ = Spell.objects.get_or_create(
        club=club, name="Ancestral Spark", edition="2024", defaults={"level": 0}
    )
    FeatureSpell.objects.get_or_create(
        feature=ancestry,
        option=ancestry.options.get(name="Brass"),
        spell=ancestry_spell,
        defaults={"level": ancestry.level},
    )
    aria = Character.objects.get(club=club, name="Aria Windrunner")
    aria.setup_open = True
    aria.save(update_fields=["setup_open"])
    alice = Membership.objects.get(user__email="alice@example.com", club=club)
    old_brannoc, _ = Character.objects.get_or_create(
        club=club,
        owner=alice,
        name="Old Brannoc",
        defaults={"char_class": "Fighter", "level": 5},
    )
    old_brannoc.char_class = "Fighter"
    old_brannoc.level = 5
    old_brannoc.died_on = timezone.localdate()
    old_brannoc.archived_at = timezone.now()
    old_brannoc.shop_open = False
    old_brannoc.save()
    _role_users(club, password)
    _borin_starting_items_done(club)
    _junk(aria)
    _point_request(club, aria)
    _player_written_items(club, aria)
    _downtime_result(aria)
    _play_session(club)
    session = PlaySession.objects.filter(club=club, cancelled=False).first()
    issue, _ = get_or_create_draft(session, NewsletterIssue.Kind.POST)
    if issue.status == NewsletterIssue.Status.DRAFT:
        issue.selection = {
            "dropped": [],
            "custom": [{"id": "1", "text": "Bring a lantern on the next expedition."}],
        }
        gm = Membership.objects.get(club=club, user__email="gm@example.com")
        freeze(issue, gm.user)
    _pets(aria)
    _invites(club, password)
    _goal(club)
    _parcel(club)
    _guest_wrapup(club, aria)
    _starting_reveal(club)
    _wrapup(club)
    _play_copy(aria, alice)


def demo_objects() -> SimpleNamespace:
    from accounts.models import Club, Membership, Message
    from agent_access.models import ProposedBatch, ProposedChange, ProposedItem
    from character_options.models import CharacterClass, Feat, OptionFeature, Subclass
    from downtime.models import DowntimeAction, DowntimePointRequest, DowntimeResult
    from items.models import Enchantment, Item
    from ledger.services import available_items
    from map.models import Encounter, HexMap, Location, MapRequest
    from newsletter.models import NewsletterIssue
    from play_sessions.models import PlaySession, Rumour, SessionTable, TableUpdate
    from play_sessions.tables import table_link
    from play_tracker.models import PlayCopy
    from player_characters.models import Character
    from quests.models import Quest
    from shops.models import Rotation, Shop, ShopBuyEntry, ShopEnchantment, ShopStock
    from spells.models import Spell

    club = Club.objects.get(slug="demo")
    batch = ProposedBatch.objects.get(idempotency_key="demo-session-1")
    wolf_den = Location.objects.get(name="Wolf Den")
    caravan = Shop.objects.get(name="Wandering Caravan")
    aria = Character.objects.get(name="Aria Windrunner")
    owned_item = Item.objects.filter(
        pk__in=[i for i, q in available_items(aria).items() if q > 0]
    ).first()
    play_session = PlaySession.objects.filter(club=club).first()
    character_class = CharacterClass.objects.filter(club=club).order_by("sort_order").first()
    enchantment = Enchantment.objects.filter(club=club).first()
    from rewards.demo import SESSION_TITLE as REWARD_SESSION_TITLE
    from rewards.models import RewardRequest

    reward_session = PlaySession.objects.get(club=club, title=REWARD_SESSION_TITLE)
    open_reward_request = RewardRequest.objects.get(
        character=aria, session=reward_session, message__status=Message.Status.OPEN
    )
    from accounts.models import ClubInviteLink
    from goals.models import ClubGoal
    from items.models import ItemTag
    from ledger.models import LootParcel
    from pets.models import Pet
    from starting_equipment.models import StartingEquipmentTemplate

    se_template = (
        StartingEquipmentTemplate.objects.filter(club=club, is_active=True).order_by("pk").first()
    )

    borin_armor = Item.objects.get(club=club, name="Chain Mail")
    play_copy = PlayCopy.objects.filter(character=aria).order_by("pk").first()
    enchant_line = ShopEnchantment.objects.filter(shop=caravan).order_by("pk").first()

    return SimpleNamespace(
        play_copy=play_copy,
        enchant_line=enchant_line,
        spell=Spell.objects.get(club=club, name="Fireball", edition="2024"),
        feat=Feat.objects.get(club=club, name="Alert", edition="2024"),
        subclass=Subclass.objects.get(
            club=club, name="Champion", edition="2024", character_class__name="Fighter"
        ),
        rumour=Rumour.objects.filter(club=club).order_by("pk").first(),
        buy_entry=ShopBuyEntry.objects.filter(shop=caravan).order_by("pk").first(),
        bundle=ProposedChange.objects.get(idempotency_key="demo-bundle", kind="bundle"),
        borin_armor=borin_armor,
        newsletter_issue=NewsletterIssue.objects.filter(
            club=club, status=NewsletterIssue.Status.PUBLISHED
        ).first(),
        owned_item=owned_item,
        club=club,
        slug=club.slug,
        enchantment=enchantment,
        aria=Character.objects.get(name="Aria Windrunner"),
        tilda=Character.objects.get(club=club, name="Tilda Brightwater"),
        borin=Character.objects.get(name="Borin Stonefist"),
        old_brannoc=Character.objects.get(club=club, name="Old Brannoc"),
        lantern=Shop.objects.get(name="The Rusty Lantern"),
        caravan=caravan,
        stock=ShopStock.objects.filter(shop=caravan).first(),
        rotation=Rotation.objects.first(),
        quest=Quest.objects.get(name="Pelts for the Tanner"),
        map=HexMap.objects.get(name="The Marches"),
        location=wolf_den,
        watchtower=Location.objects.get(name="Old Watchtower"),
        encounter=Encounter.objects.filter(location=wolf_den).first(),
        batch=batch,
        line=batch.lines.first(),
        proposed_item=ProposedItem.objects.first(),
        proposed_change=ProposedChange.objects.first(),
        parcel_change=ProposedChange.objects.get(idempotency_key="demo-gm-parcel-review"),
        retire_replace_change=ProposedChange.objects.get(
            idempotency_key="demo-item-retire-replace"
        ),
        message=Message.objects.filter(
            kind=Message.Kind.MESSAGE, status=Message.Status.OPEN
        ).first(),
        alice_membership=Membership.objects.get(user__email="alice@example.com", club=club),
        map_request=MapRequest.objects.first(),
        item=Item.objects.filter(club=club).order_by("name").first(),
        torch=Item.objects.get(club=club, name="Torch"),
        result=DowntimeResult.objects.first(),
        point_request=DowntimePointRequest.objects.first(),
        bakery=DowntimeAction.objects.get(club=club, name="Work at a bakery"),
        adventure=DowntimeAction.objects.get(club=club, name="Explore the old watchtower"),
        play_session=play_session,
        guest_wrapup=table_link(
            "wrapup",
            SessionTable.objects.get(
                session__club=club, session__title="Tracks in the snow", gm_is_guest=True
            ),
        )
        + f"&location={wolf_den.pk}",
        character_class=character_class,
        mastery_feature=OptionFeature.objects.get(
            club=club, character_class__name="Fighter", name="Melee Weapon Mastery", edition="2024"
        ),
        species_feature=OptionFeature.objects.get(
            club=club, species__name="Dragonborn", name="Draconic Ancestry", edition="2024"
        ),
        subclass_feature=OptionFeature.objects.get(
            club=club, subclass__name="Draconic Bloodline", name="Dragon Ancestor", edition="2014"
        ),
        invite_link=ClubInviteLink.objects.filter(club=club, label="Tavern notice board").first(),
        goal=ClubGoal.objects.filter(club=club, name="Rebuild the old bridge").first(),
        parcel=LootParcel.objects.filter(club=club, name="Goblin cave haul").first(),
        wren=Character.objects.get(club=club, name="Wren Thistledown"),
        wrapped_session=PlaySession.objects.get(club=club, title="Ruins of Karth"),
        table_update=TableUpdate.objects.get(
            table__session__club=club,
            status=TableUpdate.Status.PENDING,
            source=TableUpdate.Source.GUEST,
        ),
        reward_session=reward_session,
        open_reward_request=open_reward_request,
        pet=Pet.objects.get(character=aria, name="Mittens"),
        tag=ItemTag.objects.filter(club=club).order_by("name").first(),
        se_template=se_template,
        se_class_entry=se_template.class_entries.order_by("pk").first(),
        se_background_entry=se_template.background_entries.order_by("pk").first(),
        se_level_coins=se_template.level_coins.order_by("pk").first(),
        se_magic_entitlement=se_template.magic_entitlements.order_by("pk").first(),
    )


EXCLUDED = {
    "shops:stock_add_pick": "Redirects to a shop with one shop; needs an item id in the query.",
    "player_items:dismiss_all_notices": "POST only; dismisses many notices.",
    "play_sessions:session_uncancel": "POST only; undoes a cancel.",
    "accounts:member_archive_characters": "Needs a member who left; no demo member has.",
    "rewards:reward_moment": "Needs a notice linked to a reward grant; the dashboard shows it.",
    "spell_admin:turn_off": "POST only.",
    "spell_admin:turn_on": "POST only.",
    "spell_admin:grant_add": "POST only.",
    "spell_admin:grant_remove": "POST only.",
    "spells:remove": "POST only.",
    "spells:text": "A fragment that Details loads when it opens; it has no page.",
    "character_ac:wear_suggested": "POST only; redirects to the sheet.",
    "character_ac:dismiss_unworn": "POST only; redirects to the sheet.",
    "spells:swap": "Needs a spell swap offer; part 3 adds the screenshot.",
    "play_tracker:act": "POST only.",
    "play_tracker:notes": "POST only.",
    "play_tracker:rename": "POST only.",
    "play_tracker:rest": "POST only.",
    "play_tracker:start": "POST only.",
    "play_tracker:undo": "POST only.",
    "play_tracker:roster_save": "POST only.",
    "rewards:grant_undo": "POST only.",
    "rewards:mark_nothing": "POST only.",
    "rewards:outside_dismiss": "POST only.",
    "characters:bulk_award_loot": "Fragment for one container row; needs an item id.",
    "ledger:parcel_delete": "POST only.",
    "accounts:home_pin": "POST only.",
    "accounts:invite_resend": "POST only.",
    "accounts:invite_remove": "POST only; the confirm is a modal.",
    "accounts:home_unpin": "POST only.",
    "accounts:home_pin_move": "POST only.",
    "accounts:dismiss_home_notice": "POST only.",
    "accounts:dismiss_hint": "POST only.",
    "achievements:remove": "Confirm page for a GM-given achievement; capture it by hand.",
    "achievements_year:current": "Redirects to the year review page.",
    "sandbox:landing": "Demo instance only; 404 on the live site.",
    "sandbox:start": "Demo instance only; 404 on the live site.",
    "sandbox:end": "Demo instance only; 404 on the live site.",
    "sandbox:room": "JSON answer on the demo instance only; 404 on the live site.",
    "favicon": "An icon file, not a page.",
    "healthz": "A health check endpoint returning plain text, not a page.",
    "logout": "POST only.",
    "two_factor_setup": "Needs a site admin with no device; capture by hand.",
    "two_factor_verify": "Needs a site admin with a device; capture by hand.",
    "two_factor_new_codes": "Needs a site admin with a device; capture by hand.",
    "accounts:whitelist_old": "Redirects to the Invited people page.",
    "accounts:club_archive": "Confirm page for archiving a club; a reviewer captures it by hand.",
    "accounts:club_restore": "POST only.",
    "accounts:review_inbox_preview": "Fragment loaded by the inbox page.",
    "accounts:review_inbox_decide": "POST only.",
    "accounts:club_export": "Owner-only export page; a reviewer captures it by hand.",
    "accounts:club_export_download": "File download, not a page.",
    "accounts:starter_review": "Needs a new club with starter content; capture it by hand.",
    "accounts:starter_keep": "POST only.",
    "accounts:starter_keep_all": "POST only.",
    "accounts:starter_delete": "Confirm page for one starter piece; capture it by hand.",
    "accounts:club_transfer": "Offer form for the club owner; a reviewer captures it by hand.",
    "accounts:club_transfer_cancel": "POST only.",
    "transfer_accept": "POST only.",
    "transfer_decline": "POST only.",
    "items:bulk_tag": "POST only.",
    "items:bulk_untag": "POST only.",
    "items:bulk_retire": "POST only; the confirm opens from the items list.",
    "items:sheet_export_csv": "CSV download; no HTML page to screenshot.",
    "items:loot_preview": "A fragment that the shop table loads when a pack opens; it has no page.",
    "accounts:donate": "Redirect to external URL; not a page to screenshot.",
    "donate": "Redirect to external URL; not a page to screenshot.",
    "starting_equipment:template_delete": "htmx confirm fragment opened as a modal.",
    "starting_equipment:template_set_active": "POST only.",
    "starting_equipment:class_entry_delete": "htmx confirm fragment opened as a modal.",
    "starting_equipment:background_entry_delete": "htmx confirm fragment opened as a modal.",
    "starting_equipment:level_coins_delete": "htmx confirm fragment opened as a modal.",
    "starting_equipment:magic_entitlement_delete": "htmx confirm fragment opened as a modal.",
    "starting_equipment:claim": "POST only; claim starting equipment for a character.",
    "starting_equipment:request_decide": "POST only; admin/GM approve or decline.",
    "starting_equipment:request_decide_confirm": "HTMX confirm modal; needs a starting request PK.",
    "starting_equipment:request_status": "HTMX partial for a request status row.",
    "starting_equipment:magic_request": "New magic item request modal; needs a slot pk.",
    "starting_equipment:magic_request_decide": "Club admin approve/decline magic item request.",
    "starting_equipment:magic_request_decide_confirm": "HTMX confirm modal; magic item request PK.",
    "starting_equipment:magic_step": "New magic starting items step; "
    "screenshot deferred to review.",
    "starting_equipment:magic_pick": "New magic item pick modal; screenshot deferred to review.",
    "mcp": "A JSON-RPC endpoint, not a page.",
    "mcp_club": "A JSON-RPC endpoint, not a page.",
    "oauth2_provider:oauth-server-metadata": "A JSON metadata document.",
    "oauth2_provider:oauth-resource-metadata": "A JSON metadata document.",
    "oauth2_provider:oauth-resource-metadata-path": "A JSON metadata document.",
    "oauth2_provider:authorize": "Needs a registered OAuth client and PKCE parameters.",
    "oauth2_provider:token": "A JSON API.",
    "oauth2_provider:revoke-token": "A JSON API.",
    "oauth2_provider:dcr-register": "A JSON API.",
    "oauth2_provider:dcr-register-management": "A JSON API.",
    "accounts:message_status": "POST only.",
    "accounts:message_bulk_status": "POST only.",
    "site_account_plan": "POST only; site admin sets an account's plan.",
    "site_feedback_token_revoke": "POST only; site admin revokes a site feedback token.",
    "site_feedback_status": "POST only; site admin changes a report's status.",
    "characters:open_container": "POST only; opens a container from the character sheet via htmx.",
    "characters:select": "POST only.",
    "characters:todo_badges": "htmx fragment for the character switcher, not a page.",
    "characters:shop_toggle": "POST only.",
    "characters:preview": "JSON endpoint for tooltip preview, not a page.",
    "items:restore": "POST only.",
    "items:delete": "POST only.",
    "shops:street_settings": "POST only.",
    "shops:stock_remove": "POST only.",
    "shops:buy_entry_remove": "POST only.",
    "shops:buy_tag_entry_remove": "POST only.",
    "shops:enchantment_line_remove": "POST only.",
    "shops:rotation_delete": "POST only.",
    "shops:stock_fragment": "An htmx partial with no layout; `shops-detail-*` shows it.",
    "shops:enchanting_fragment": "An htmx partial with no layout; `shops-detail-*` shows it.",
    "shops:greeting_fragment": "An htmx partial with no layout; `shops-detail-*` shows it.",
    "shops:favorite_toggle": "POST only; htmx endpoint for favorite toggle.",
    "shops:stall_favorite_toggle": "POST only; htmx endpoint for stall favorite toggle.",
    "wishlist:toggle": "POST only; htmx endpoint for wishlist toggle.",
    "map:request_approve": "POST only.",
    "map:request_decline": "POST only.",
    "map:request_bulk_approve": (
        "HTMX modal endpoint requiring `?requests=` IDs; opened from `map-requests`."
    ),
    "quests:turn_in": "POST only; turn-in is an inline form on `quests-detail`.",
    "quests:turn_in_all": "POST only; turn-in-all is a button on `quests-index`.",
    "quests:delete": "POST only.",
    "downtime:saving_set": "POST only.",
    "downtime:saving_stop": "POST only.",
    "downtime:spend": "POST only.",
    "downtime:request_approve": "POST only.",
    "downtime:request_decline": "POST only.",
    "downtime:adventure_continue": "Screenshot deferred to review stage (story A64).",
    "agent_access:connection_revoke": "POST only.",
    "agent_access:batch_confirm": "POST only.",
    "agent_access:batch_discard": "POST only.",
    "agent_access:batch_line_edit": "POST only.",
    "agent_access:batch_line_remove": "POST only.",
    "agent_access:batch_reverse": "POST only.",
    "agent_access:proposed_item_approve": "POST only.",
    "agent_access:proposed_item_reject": "POST only.",
    "agent_access:change_approve": "POST only.",
    "agent_access:change_reject": "POST only.",
    "agent_access:change_undo": "POST only.",
    "agent_access:change_edit": "POST only.",
    "agent_access:change_bulk_approve": "POST only.",
    "agent_access:change_bulk_reject": "POST only.",
    "agent_access:change_bulk_confirm": "POST only.",
    "agent_access:change_send_to_site_admins": "POST only; forwards proposal to site admins.",
    "agent_access:bundle_approve": "POST only.",
    "agent_access:bundle_reject": "POST only.",
    "agent_access:bundle_undo": "POST only.",
    "agent_access:bundle_child_approve": "POST only.",
    "accounts:quick_action_sell_junk": "HTMX partial endpoint for sell junk modal.",
    "accounts:quick_action_buy_potions": "HTMX partial endpoint for buy potions modal.",
    "accounts:character_preview": "HTMX partial (JSON), not a page.",
    "accounts:dashboard_partial": "HTMX partial, not a page.",
    "accounts:dashboard_downtime_spend": "HTMX partial endpoint for downtime spend wheel modal.",
    "accounts:dashboard_quest_turnin": "HTMX partial endpoint for quest turn-in modal.",
    "accounts:consumable_consume_partial": "HTMX partial endpoint for consumable confirm modal.",
    "shops:remove_enchantment": "HTMX partial endpoint for the remove enchantment modal.",
    "shops:sell_junk_pick": "HTMX partial endpoint for shop picker modal.",
    "characters:setup_next": "GET redirect to the next setup step.",
    "characters:setup_finish": "POST only; closes the setup guide.",
    "characters:favorite": "POST only; toggles item favorite on character sheet.",
    "play_sessions:rsvp_set": "POST only; set RSVP answer for a session.",
    "characters:death": "Redirects on GET.",
    "characters:death_undo": "POST only.",
    "character_build:marks": "htmx modal fragment opened from the sheet; a plain GET redirects.",
    "character_build:number_adjust": "htmx modal opened from the sheet; a plain GET redirects.",
    "character_build:number_adjust_key": "htmx modal opened from the sheet; a plain GET redirects.",
    "character_build:abilities_roll": "POST-only; redirects to the abilities page.",
    "character_build:abilities_undo": "POST-only; redirects to the abilities page.",
    "character_build:hit_point_clear": "POST only.",
    "characters:starting_items_mark_done": "POST only; redirects to the sheet.",
    "characters:starting_items_undo": "POST only; redirects to the sheet.",
    # Invite links stub views (stories U555-U558)
    "invites:link_off": "POST only.",
    "invites:link_auto": "POST only.",
    "invites:link_qr": "SVG file, not a page.",
    "invites:approve": "POST only.",
    "invites:decline": "POST only.",
    "invites:resend": "POST only.",
    "join_confirm": "Needs a live one-time token from an email; capture it by hand.",
    "join_check_email": "Needs the sign-up session; capture it by hand after a sign-up.",
    "join_resend": "POST only.",
    "offer_accept": "Email offer page (story U558): GET shows Accept/Decline for the invited user.",
    "offer_decline": "POST only (story U558).",
    # archive and unarchive are implemented (U144), archived is implemented (U145)
    "play_sessions:report_csv": "CSV export; no HTML page to screenshot.",
    "characters:export_csv": "CSV download; no HTML page to screenshot.",
    "ledger:export_csv": "CSV download; no HTML page to screenshot.",
    "mail_public:email_rsvp": "Requires a valid RSVP token; not a demo page.",
    # P3 calendar URLs: club-scoped calendar page, admin-only feed reset (POST),
    # and the public token feed (needs a real token; not a demo page).
    "play_sessions:feed_reset": "POST only; admin resets the calendar link.",
    "play_sessions_public:feed": "Needs a real feed token; not a demo page.",
    "play_sessions:rumour_close": "POST only.",
    "play_sessions:rumour_reopen": "POST only.",
    "play_sessions:rumour_interest": "POST only.",
    # character_options - admin only, HTMX modals
    "character_options:index": "Admin redirect to species list.",
    "character_options:archive": "POST only.",
    "character_options:custom_add": "POST only.",
    "character_options:custom_match": "POST only.",
    "character_options:custom_keep": "POST only.",
    "character_options:custom_dismiss": "POST only.",
    "characters:xp_add": "POST only.",
    "characters:level_up": "POST only.",
    "character_options:restore": "POST only.",
    "character_options:move": "POST only.",
    "character_options:feat_archive": "POST only.",
    "character_options:feat_restore": "POST only.",
    "character_options:feat_move": "POST only.",
    "character_options:subclass_archive": "POST only.",
    "character_options:subclass_restore": "POST only.",
    "character_options:subclass_move": "POST only.",
    "character_options:feature_archive": "POST only.",
    "character_options:feature_restore": "POST only.",
    "character_options:feature_move": "POST only.",
    "character_options:feature_option_add": "POST only.",
    "character_options:feature_option_edit": "POST only.",
    "character_options:feature_option_archive": "POST only.",
    "character_options:feature_option_restore": "POST only.",
    "character_options:feature_option_delete": "POST only.",
    # items:tags - admin only, HTMX modals
    "items:tag_retire": "POST only.",
    "items:tag_restore": "POST only.",
    "items:enchantment_retire": "POST only.",
    "items:enchantment_restore": "POST only.",
    "items:enchantment_preview": "POST only; the live preview fragment.",
    # play_sessions schedule - club-scoped, need specific session/club state
    "play_sessions:table_add": "POST only.",
    "play_sessions:table_remove": "POST only.",
    "play_sessions:table_guest": "POST only.",
    "play_sessions:session_guest_add": "POST only.",
    "play_sessions:session_guest_remove": "POST only.",
    "play_sessions:session_cancel": "POST only; cancels a session.",
    "play_sessions:session_cancel_reason": "POST only; saves the reason on a cancelled session.",
    # Play session attendance URLs require a session PK and club context
    "play_sessions:initiative_send": "Needs a saved pick; reached from the picker's Next button.",
    "play_sessions:wrapup_no_loot": "POST only.",
    "play_sessions:wrapup_undo": "POST only.",
    "play_sessions:rsvp_for": "POST-only RSVP override; requires session PK and club context.",
    "play_sessions:bringing": "POST-only HTMX endpoint; creates an AttendanceHint.",
    # Mail contact/test email (E10, E11)
    "mail:contact_email": "HTMX partial for contact email card on club settings page.",
    "mail:test_email": "HTMX partial for test email card on club settings page.",
    # Mail change email (E9)
    "mail_public:confirm_email": "Requires a valid email change token; not a demo page.",
    # Mail welcome URLs (E3)
    "mail:welcome_resend": "POST only; resend welcome email from People page.",
    "mail:welcome_show_link": "POST only; shows fresh welcome link once (never cached).",
    "mail_public:welcome_set_password": "Needs a one-time token; not a demo page.",
    "mail_public:welcome_new_link": "POST only; emails a new sign-in link for an expired link.",
    # Mail preferences (E8)
    "mail_public:unsubscribe": "Needs a one-time token; not a demo page.",
    # Mail forgot password (E4)
    "mail_public:reset_password": "Needs a one-time token; not a demo page.",
    "accounts:member_reactivate": "POST only.",
    # Mail log clear flag and webhook (E2)
    "mail:clear_flag": "POST only; club admin clears do-not-email flag for an address.",
    "mail_public:webhook_resend": "POST only; Resend webhook endpoint.",
    "items:picker_search": "HTMX partial endpoint for item picker search results; not a full page.",
    "items:picker_enchantments": "JSON endpoint for the enchanted-item picker; not a full page.",
    "items:picker_enchantment_bases": "JSON endpoint of the enchanted-item picker; not a page.",
    "items:picker_enchantment_resolve": "POST-only JSON of the enchanted picker; not a page.",
    "character_build:choice_change": "HTMX modal to change a pick; opened from the choices page.",
    "character_build:choices_deck": "GET redirect to the first open card or the summary.",
    "character_build:choice_clear": "HTMX confirm modal to clear a pick; not a page.",
    "player_items:add": "HTMX add-item modal fragment from character sheet.",
    "player_items:edit": "HTMX edit-item modal fragment from character sheet.",
    "player_items:remove": "HTMX remove confirm modal from character sheet.",
    "player_items:leave_as_is": "POST only; marks a group as left as is.",
    "player_items:leave_as_is_confirm": "HTMX confirm modal for leave-as-is; not a full page.",
    "player_items:merge_form": "HTMX modal for merge form; opened from review page.",
    "player_items:merge_confirm": "POST only; confirms merge from preview modal.",
    "player_items:dismiss_notice": "POST only; dismisses a player notice via htmx.",
    "player_items:suggest": "HTMX partial endpoint for item suggestions; not a page.",
    "goals:give": "POST only; answers 405 on GET.",
    "goals:rewards": "POST only; answers 405 on GET.",
    "goals:plan_rewards": "POST only; answers 405 on GET.",
    "goals:unplan_reward": "POST only; answers 405 on GET.",
    "pets:activate": "POST only.",
    "pets:rename": "POST only.",
    "pets:show": "POST only.",
    # Newsletter management routes need GM actions or draft fixtures.
    "newsletter:preview": "Needs an unpublished issue and a GM login.",
    "newsletter:pre_edit": "Opening the editor creates a pre-session draft.",
    "newsletter:post_edit": "Opening the editor creates a post-session draft.",
    "newsletter:publish": "POST only. Publishes a draft issue.",
}


def _c(name, *args):
    """A club-scoped URL builder: reverse(name, [slug, *attrs of demo])."""

    def build(d):
        return reverse(name, args=[d.slug, *[_get(d, a) for a in args]])

    return build


def _open_session_url(name):
    """The URL of the upcoming demo session that is not cancelled or played."""

    def build(d):
        from play_sessions.models import PlaySession

        session = PlaySession.objects.get(club_id=d.club.pk, title="Return to the Wolf Den")
        return reverse(name, args=[d.slug, session.pk])

    return build


def _aria_card(name):
    """The URL of Aria's first deck card, for the page `name`."""

    def build(d):
        from character_build import deck

        card = deck.build_deck(d.aria)[0]
        return reverse(f"character_build:{name}", args=[d.slug, d.aria.pk, card.feature.pk])

    return build


def _get(d, path):
    obj = d
    for part in path.split("."):
        obj = getattr(obj, part)
    return obj


def _adventure_builder(d):
    from downtime.models import AdventureChoice

    choice = (
        AdventureChoice.objects.filter(prompt__action=d.adventure, outcome__entries__shown=False)
        .order_by("prompt__order", "pk")
        .first()
    )
    url = reverse("downtime:adventure_builder", args=[d.slug, d.adventure.pk])
    if choice is None:
        return url
    return f"{url}?prompt=prompt_{choice.prompt_id}&choice={choice.order}"


def _tile(d):
    t = d.location.tile
    return reverse("map:tile", args=[d.slug, d.map.pk, t.q, t.r])


def _build_pages() -> list[Page]:
    P = Page
    table_update_url = _c(
        "play_sessions:table_update", "table_update.table.session_id", "table_update.pk"
    )
    pages = [
        P("login", "anon", lambda d: reverse("login")),
        P("about", "anon", lambda d: reverse("about")),
        P("plans", "anon", lambda d: reverse("plans")),
        P("changelog", "anon", lambda d: reverse("changelog")),
        P("changelog-alice", "alice", lambda d: reverse("changelog")),
        P("home-alice", "alice", lambda d: reverse("your_clubs")),
        P("home-site-admin", "site_admin", lambda d: reverse("your_clubs")),
        P("password-change", "alice", lambda d: reverse("password_change")),
        P("club-home-alice", "alice", lambda d: reverse("club_home", args=[d.slug])),
        P("club-home-gm", "gm", lambda d: reverse("club_home", args=[d.slug])),
        P(
            "topbar-menu-open",
            "alice",
            lambda d: reverse("club_home", args=[d.slug]),
            action="menu_open",
            widths=(390,),
            audit_widths=(768, 390),  # the toggler only shows below 992 px
        ),
        P(
            "topbar-menu-open-gm",
            "gm",
            lambda d: reverse("club_home", args=[d.slug]),
            action="menu_open",
            widths=(390,),
            audit_widths=(768, 390),
        ),
        P(
            "topbar-menu-open-club-admin",
            "club_admin",
            lambda d: reverse("club_home", args=[d.slug]),
            action="menu_open",
            widths=(390,),
            audit_widths=(768, 390),
        ),
        P(
            "topbar-menu-open-site-admin",
            "site_admin",
            lambda d: reverse("club_home", args=[d.slug]),
            action="menu_open",
            widths=(390,),
            audit_widths=(768, 390),
        ),
        # accounts
        P("accounts-index", "gm", _c("accounts:index")),
        P("accounts-leave-club", "alice", _c("accounts:leave_club")),
        P("accounts-search", "alice", _c("accounts:search")),
        P("accounts-whitelist", "gm", _c("accounts:whitelist")),
        P("accounts-reset-password", "gm", _c("accounts:reset_password", "alice_membership.pk")),
        P(
            "accounts-member-deactivate",
            "gm",
            _c("accounts:member_deactivate", "alice_membership.pk"),
        ),
        P("accounts-message-new", "alice", _c("accounts:message_new")),
        P("accounts-stock-request-new", "alice", _c("accounts:stock_request_new")),
        P("accounts-message-inbox", "gm", _c("accounts:message_inbox")),
        P("accounts-message-grant", "gm", _c("accounts:message_give_coins", "message.pk")),
        P(
            "inbox-grant-modal",
            "gm",
            _c("accounts:message_inbox"),
            action="grant_modal",
            modal_url=_c("accounts:message_give_coins", "message.pk"),
        ),
        # site admin
        P("site-clubs", "site_admin", lambda d: reverse("site_clubs")),
        P("site-accounts", "site_admin", lambda d: reverse("site_accounts")),
        P("site-club-new", "site_admin", lambda d: reverse("site_club_new")),
        P("site-settings", "site_admin", lambda d: reverse("site_settings")),
        P("site-design", "site_admin", lambda d: reverse("site_design")),
        P("site-feedback", "site_admin", lambda d: reverse("site_feedback")),
        P("site-feedback-tokens", "site_admin", lambda d: reverse("site_feedback_tokens")),
        P("site-feedback-new", "alice", lambda d: reverse("feedback_new")),
        # accounts club settings
        P("accounts-club-settings", "gm", _c("accounts:club_settings")),
        P("accounts-plan-use", "gm", _c("accounts:club_plan_use")),
        P("accounts-cleared-points", "gm", _c("accounts:club_cleared_points")),
        # Mail preferences (E8)
        P("mail:preferences", "alice", _c("mail:preferences"), widths=BOTH),
        # characters
        P("characters-directory-alice", "alice", _c("characters:directory")),
        P("characters-index-gm", "gm", _c("characters:index")),
        P("characters-archived-alice", "alice", _c("characters:archived")),
        P("characters-archived-gm", "gm", _c("characters:archived")),
        P("characters-fallen-alice", "alice", _c("characters:fallen")),
        P("characters-fallen-gm", "gm", _c("characters:fallen")),
        P("characters-create", "alice", _c("characters:create")),
        P(
            "character-build-preview-gm",
            "gm",
            lambda d: _c("character_build:preview")(d) + f"?class={d.character_class.pk}:3",
        ),
        P("characters-slips-gm", "gm", _c("characters:slips")),
        P("characters-slips-alice", "alice", _c("characters:slips")),
        P("characters-detail-alice", "alice", _c("characters:detail", "aria.pk")),
        P("characters-setup-alice", "alice", _c("characters:setup", "aria.pk")),
        P("characters-setup-about-alice", "alice", _c("characters:setup_about", "aria.pk")),
        P("character-choices-alice", "alice", _c("character_build:choices", "aria.pk")),
        P("character-choices-card-alice", "alice", _aria_card("choices_card")),
        P("character-choices-pick-alice", "alice", _aria_card("choices_pick")),
        P("character-choices-done-alice", "alice", _c("character_build:choices_done", "aria.pk")),
        P("character-abilities-alice", "alice", _c("character_build:abilities", "aria.pk")),
        P("characters-detail-gm", "gm", _c("characters:detail", "aria.pk")),
        P("characters-edit", "alice", _c("characters:edit", "aria.pk")),
        P("characters-handover", "gm", _c("characters:handover", "aria.pk")),
        P("characters-adjust", "gm", _c("characters:adjust", "aria.pk")),
        P("characters-consume", "gm", _c("characters:consume", "aria.pk")),
        P("characters-transfer", "gm", _c("characters:transfer", "aria.pk")),
        P("characters-transfer-dead", "gm", _c("characters:transfer", "old_brannoc.pk")),
        P(
            "characters-consume-player",
            "alice",
            _c("characters:player_consume", "aria.pk", "owned_item.pk"),
        ),
        P("characters-print-items", "alice", _c("characters:print_items", "aria.pk")),
        P("play-tracker-table-sheet", "alice", _c("play_tracker:table_sheet", "aria.pk")),
        P("spells-choose", "alice", _c("spells:choose", "aria.pk")),
        P("play-tracker-table-sheet-cleric", "bob", _c("play_tracker:table_sheet", "tilda.pk")),
        P("spells-choose-cleric", "bob", _c("spells:choose", "tilda.pk")),
        P("spells-history", "alice", _c("spells:history", "aria.pk")),
        P("play-tracker-list", "alice", _c("play_tracker:list", "aria.pk")),
        P("play-tracker-play-copy", "alice", _c("play_tracker:play_copy", "play_copy.pk")),
        P("play-tracker-delete", "alice", _c("play_tracker:delete", "play_copy.pk")),
        P("play-tracker-table-sheets", "gm", _c("play_tracker:table_sheets")),
        P("play-tracker-table-sheets-print", "gm", _c("play_tracker:table_sheets_print")),
        P("play-tracker-roster", "gm", _c("play_tracker:roster", "play_session.pk")),
        P("play-tracker-roster-clear", "gm", _c("play_tracker:roster_clear", "play_session.pk")),
        P("play-tracker-roster-paper", "gm", _c("play_tracker:roster_paper")),
        P("character-hit-points", "alice", _c("character_build:hit_points", "aria.pk")),
        P(
            "character-hit-points-history",
            "alice",
            _c("character_build:hit_points_history", "aria.pk"),
        ),
        P(
            "shops-enchant",
            "alice",
            _c("shops:enchant", "caravan.pk", "enchant_line.pk"),
        ),
        P(
            "character-ac-method",
            "alice",
            lambda d: _c("character_ac:method", "aria.pk")(d) + "?to=worked",
        ),
        P("character-ac-worn", "gm", _c("character_ac:worn", "borin.pk", "borin_armor.pk")),
        P(
            "characters-year-review",
            "alice",
            lambda d: reverse(
                "achievements_year:detail", args=[d.slug, d.aria.pk, date.today().year]
            ),
        ),
        P("characters-print-session-pack", "alice", _c("characters:print_session_pack", "aria.pk")),
        P("pets-corral", "alice", _c("pets:corral")),
        # downtime
        P("downtime-play", "alice", lambda d: reverse("downtime:play", args=[d.slug])),
        P("downtime-actions", "gm", lambda d: reverse("downtime:actions", args=[d.slug])),
        P("downtime-action-new", "gm", lambda d: reverse("downtime:action_new", args=[d.slug])),
        # stats
        P("characters-stats-alice", "alice", _c("characters:stats")),
        P("characters-stats-gm", "gm", _c("characters:stats")),
        # items
        P("items-index", "alice", _c("items:index")),
        P("items-index-site-admin", "site_admin", _c("items:index")),
        P("items-index-gm", "gm", _c("items:index")),
        P(
            "items-index-search",
            "alice",
            lambda d: reverse("items:index", args=[d.slug]) + "?q=rope",
        ),
        P(
            "items-index-search-gm",
            "gm",
            lambda d: reverse("items:index", args=[d.slug]) + "?q=rope",
        ),
        P("options-feats", "club_admin", _c("character_options:feat_list")),
        P("spells-list", "alice", _c("spells:list")),
        P("spells-detail", "alice", _c("spells:detail", "spell.pk")),
        P("options-spells", "club_admin", _c("spell_admin:list")),
        P("options-spells-new", "club_admin", _c("spell_admin:create")),
        P("options-spell-detail", "club_admin", _c("spell_admin:detail", "spell.pk")),
        P("options-spell-edit", "club_admin", _c("spell_admin:edit", "spell.pk")),
        P("options-spell-delete", "club_admin", _c("spell_admin:delete", "spell.pk")),
        P("play-sessions-calendar", "gm", _c("play_sessions:calendar")),
        P("play-sessions-story", "alice", _c("play_sessions:story")),
        P("play-sessions-calendar-player", "alice", _c("play_sessions:calendar")),
        P("play-sessions-create", "gm", _c("play_sessions:session_create")),
        P("play-sessions-edit", "gm", _c("play_sessions:session_edit", "play_session.pk")),
        P(
            "play-sessions-cancel-confirm",
            "gm",
            _open_session_url("play_sessions:session_cancel_confirm"),
        ),
        P("play-sessions-attendance", "gm", _c("play_sessions:attendance", "play_session.pk")),
        P("play-sessions-seating", "gm", _c("play_sessions:seating", "play_session.pk")),
        P("play-sessions-recap-edit", "gm", _c("play_sessions:recap_edit", "wrapped_session.pk")),
        P("rumour-create", "gm", _c("play_sessions:rumour_create")),
        P("rumour-edit", "gm", _c("play_sessions:rumour_edit", "rumour.pk")),
        P("play-sessions-feed-reset-confirm", "gm", _c("play_sessions:feed_reset_confirm")),
        P("pets-shared", "alice", _c("pets:shared")),
        P("pets-manage", "gm", _c("pets:manage")),
        P("pets-create", "gm", _c("pets:create")),
        P("pets-detail", "gm", _c("pets:detail", "pet.pk")),
        P("pets-edit", "gm", _c("pets:edit", "pet.pk")),
        P("pets-remove", "gm", _c("pets:remove", "pet.pk")),
        P("pets-reassign", "gm", _c("pets:reassign", "pet.pk")),
        P("pets-copy", "gm", _c("pets:copy", "pet.pk")),
        P("pets-sell", "alice", _c("pets:sell", "pet.pk")),
        P("starting-equipment-templates", "gm", _c("starting_equipment:templates")),
        P("starting-equipment-template-create", "gm", _c("starting_equipment:template_create")),
        P(
            "starting-equipment-template-detail",
            "gm",
            _c("starting_equipment:template_detail", "se_template.pk"),
        ),
        P(
            "starting-equipment-template-edit",
            "gm",
            _c("starting_equipment:template_edit", "se_template.pk"),
        ),
        P(
            "starting-equipment-class-entries",
            "gm",
            _c("starting_equipment:class_entry_list", "se_template.pk"),
        ),
        P(
            "starting-equipment-class-entry-create",
            "gm",
            _c("starting_equipment:class_entry_create", "se_template.pk"),
        ),
        P(
            "starting-equipment-class-entry-edit",
            "gm",
            _c("starting_equipment:class_entry_edit", "se_template.pk", "se_class_entry.pk"),
        ),
        P(
            "starting-equipment-background-entries",
            "gm",
            _c("starting_equipment:background_entry_list", "se_template.pk"),
        ),
        P(
            "starting-equipment-background-entry-create",
            "gm",
            _c("starting_equipment:background_entry_create", "se_template.pk"),
        ),
        P(
            "starting-equipment-background-entry-edit",
            "gm",
            _c(
                "starting_equipment:background_entry_edit",
                "se_template.pk",
                "se_background_entry.pk",
            ),
        ),
        P(
            "starting-equipment-level-coins",
            "gm",
            _c("starting_equipment:level_coins_list", "se_template.pk"),
        ),
        P(
            "starting-equipment-level-coins-create",
            "gm",
            _c("starting_equipment:level_coins_create", "se_template.pk"),
        ),
        P(
            "starting-equipment-level-coins-edit",
            "gm",
            _c("starting_equipment:level_coins_edit", "se_template.pk", "se_level_coins.pk"),
        ),
        P(
            "starting-equipment-magic-entitlements",
            "gm",
            _c("starting_equipment:magic_entitlement_list", "se_template.pk"),
        ),
        P(
            "starting-equipment-magic-entitlement-create",
            "gm",
            _c("starting_equipment:magic_entitlement_create", "se_template.pk"),
        ),
        P(
            "starting-equipment-magic-entitlement-edit",
            "gm",
            _c(
                "starting_equipment:magic_entitlement_edit",
                "se_template.pk",
                "se_magic_entitlement.pk",
            ),
        ),
        P(
            "options-background-create",
            "club_admin",
            lambda d: reverse("character_options:create", args=[d.slug, "backgrounds"]),
        ),
        P(
            "options-class-create",
            "club_admin",
            lambda d: reverse("character_options:create", args=[d.slug, "classes"]),
        ),
        P(
            "options-class-edit",
            "club_admin",
            lambda d: reverse(
                "character_options:edit", args=[d.slug, "classes", d.character_class.pk]
            ),
        ),
        P(
            "options-class-delete",
            "club_admin",
            lambda d: reverse(
                "character_options:delete", args=[d.slug, "classes", d.character_class.pk]
            ),
        ),
        P("options-custom-values", "club_admin", _c("character_options:custom_values")),
        P("options-feat-create", "club_admin", _c("character_options:feat_create")),
        P("options-feat-edit", "club_admin", _c("character_options:feat_edit", "feat.pk")),
        P("options-feat-delete", "club_admin", _c("character_options:feat_delete", "feat.pk")),
        P(
            "options-subclass-create",
            "club_admin",
            _c("character_options:subclass_create", "character_class.pk"),
        ),
        P(
            "options-subclass-edit",
            "club_admin",
            _c("character_options:subclass_edit", "subclass.character_class_id", "subclass.pk"),
        ),
        P(
            "options-subclass-delete",
            "club_admin",
            _c("character_options:subclass_delete", "subclass.character_class_id", "subclass.pk"),
        ),
        P("items-tag-create", "club_admin", _c("items:tag_create")),
        P("items-tag-rename", "club_admin", _c("items:tag_rename", "tag.pk")),
        P("items-tag-delete", "club_admin", _c("items:tag_delete", "tag.pk")),
        P(
            "items-enchantment-delete",
            "club_admin",
            _c("items:enchantment_delete", "enchantment.pk"),
        ),
        P("items-convert", "club_admin", _c("items:convert", "torch.pk")),
        P("messages-detail", "gm", _c("accounts:message_detail", "message.pk")),
        P("achievements-give", "gm", _c("achievements:give", "aria.pk")),
        P("characters-bulk-award", "gm", _c("characters:bulk_award")),
        P("newsletter-correct", "gm", _c("newsletter:correct", "newsletter_issue.pk")),
        P("forgot-password", "anon", lambda d: reverse("mail_public:forgot_password")),
        P("downtime-adventure-start", "alice", _c("downtime:adventure_start", "adventure.pk")),
        P(
            "options-classes",
            "club_admin",
            lambda d: reverse("character_options:list", args=[d.slug, "classes"]),
        ),
        P(
            "options-subclasses",
            "club_admin",
            _c("character_options:subclass_list", "character_class.pk"),
        ),
        P(
            "options-features",
            "club_admin",
            lambda d: reverse(
                "character_options:feature_list",
                args=[d.slug, "classes", d.character_class.pk],
            ),
        ),
        P(
            "options-feature-create",
            "club_admin",
            lambda d: reverse(
                "character_options:feature_create",
                args=[d.slug, "classes", d.character_class.pk],
            ),
        ),
        P(
            "options-feature-delete",
            "club_admin",
            lambda d: reverse(
                "character_options:feature_delete",
                args=[
                    d.slug,
                    "classes",
                    d.mastery_feature.character_class_id,
                    d.mastery_feature.pk,
                ],
            ),
        ),
        P(
            "options-weapon-mastery-feature",
            "club_admin",
            lambda d: (
                reverse(
                    "character_options:feature_edit",
                    args=[
                        d.slug,
                        "classes",
                        d.mastery_feature.character_class_id,
                        d.mastery_feature.pk,
                    ],
                )
                + "#feature-choice"
            ),
        ),
        P(
            "options-subclass-feature-grants",
            "club_admin",
            lambda d: (
                reverse(
                    "character_options:feature_edit",
                    args=[
                        d.slug,
                        "subclasses",
                        d.subclass_feature.subclass_id,
                        d.subclass_feature.pk,
                    ],
                )
                + "#feature-spells-section"
            ),
        ),
        P(
            "options-species-feature-grants",
            "club_admin",
            lambda d: (
                reverse(
                    "character_options:feature_edit",
                    args=[d.slug, "species", d.species_feature.species_id, d.species_feature.pk],
                )
                + "#feature-spells-section"
            ),
        ),
        P("items-tags", "club_admin", _c("items:tags")),
        P("items-enchantments", "club_admin", _c("items:enchantments")),
        P("items-enchantment-create", "club_admin", _c("items:enchantment_create")),
        P("items-enchantment-edit", "club_admin", _c("items:enchantment_edit", "enchantment.pk")),
        P("items-create", "gm", _c("items:create")),
        P("items-detail", "alice", _c("items:detail", "item.pk")),
        P("items-retire", "club_admin", _c("items:retire", "item.pk")),
        P("items-where-to-buy", "alice", _c("items:where_to_buy", "item.pk")),
        P("items-edit", "gm", _c("items:edit", "item.pk")),
        P("items-loot-cards-picker", "gm", _c("items:loot_cards_picker")),
        P(
            "items-loot-cards-print",
            "gm",
            lambda d: reverse("items:loot_cards_print", args=[d.slug]) + f"?qty_{d.item.pk}=1",
        ),
        # downtime agenda
        P("downtime-agenda", "gm", _c("downtime:agenda")),
        P("downtime-agenda-action-new", "gm", _c("downtime:agenda_action_create")),
        # shops
        P("shops-index", "alice", _c("shops:index")),
        P(
            "shops-index-filter-open",
            "alice",
            _c("shops:index"),
            action="filter_open",
            widths=(390,),
            audit_widths=(390,),
        ),
        P("shops-detail-lantern", "alice", _c("shops:detail", "lantern.pk")),
        P("shops-detail-caravan", "alice", _c("shops:detail", "caravan.pk")),
        P("shops-buy", "alice", _c("shops:buy", "caravan.pk", "stock.pk")),
        P(
            "shops-buy-modal",
            "alice",
            _c("shops:detail", "caravan.pk"),
            action="buy_modal",
            modal_url=_c("shops:buy", "caravan.pk", "stock.pk"),
        ),
        P("shops-manage-list", "gm", _c("shops:manage_list")),
        P("shops-manage-create", "gm", _c("shops:manage_create")),
        P("shops-manage-edit", "gm", _c("shops:manage_edit", "caravan.pk")),
        P("shops-stock-add", "gm", _c("shops:stock_add", "caravan.pk")),
        P("shops-lines", "gm", _c("shops:shop_lines", "caravan.pk")),
        P("shops-buy-entry-add", "gm", _c("shops:buy_entry_add", "caravan.pk")),
        P("shops-buy-entry-edit", "gm", _c("shops:buy_entry_edit", "caravan.pk", "buy_entry.pk")),
        P("shops-buy-tag-entry-add", "gm", _c("shops:buy_tag_entry_add", "caravan.pk")),
        P(
            "shops-enchantment-line-add",
            "gm",
            _c("shops:enchantment_line_add", "caravan.pk"),
        ),
        P(
            "shops-enchantment-line-edit",
            "gm",
            _c("shops:enchantment_line_edit", "caravan.pk", "enchant_line.pk"),
        ),
        P("shops-stock-edit", "gm", _c("shops:stock_edit", "caravan.pk", "stock.pk")),
        P("shops-rotation-list", "gm", _c("shops:rotation_list")),
        P("shops-rotation-create", "gm", _c("shops:rotation_create")),
        P("shops-rotation-edit", "gm", _c("shops:rotation_edit", "rotation.pk")),
        P(
            "shops-rotation-copy-stock",
            "gm",
            _c("shops:rotation_copy_stock", "rotation.pk"),
        ),
        # ledger
        P("ledger-index", "gm", _c("ledger:index")),
        P("economy-index", "gm", _c("economy:index")),
        P("choices-history-gm", "gm", _c("character_build:choices_history", "aria.pk")),
        P("abilities-history-gm", "gm", _c("character_build:abilities_history", "aria.pk")),
        P("character-classes-alice", "alice", _c("characters:classes", "aria.pk")),
        P("ledger-character-history", "alice", _c("ledger:character_history", "aria.pk")),
        # map
        P("map-index-alice", "alice", _c("map:index")),
        P("map-index-gm", "gm", _c("map:index")),
        P("map-detail-alice", "alice", _c("map:detail", "map.pk")),
        P("map-detail-gm", "gm", _c("map:detail", "map.pk")),
        P("map-tile", "alice", _tile),
        P(
            "map-tile-modal",
            "alice",
            _c("map:detail", "map.pk"),
            action="tile_modal",
            modal_url=_tile,
        ),
        P("map-create", "gm", _c("map:map_create")),
        P("map-edit", "gm", _c("map:map_edit", "map.pk")),
        P("map-terrain-paint", "gm", _c("map:terrain_paint", "map.pk")),
        P(
            "map-location-create",
            "gm",
            lambda d: reverse("map:location_create", args=[d.slug, d.map.pk, 2, 0]),
        ),
        P(
            "map-tile-terrain",
            "gm",
            lambda d: reverse("map:tile_terrain", args=[d.slug, d.map.pk, 2, 0]),
        ),
        P("map-location-edit", "gm", _c("map:location_edit", "location.pk")),
        P("map-location-delete", "gm", _c("map:location_delete", "location.pk")),
        P("map-encounter-create", "gm", _c("map:encounter_create", "location.pk")),
        P("map-encounter-edit", "gm", _c("map:encounter_edit", "encounter.pk")),
        P("map-encounter-delete", "gm", _c("map:encounter_delete", "encounter.pk")),
        P("map-requests", "gm", _c("map:requests")),
        P("map-request-visit", "alice", _c("map:request_visit", "map.pk")),
        P(
            "map-request-credit",
            "alice",
            lambda d: reverse("map:request_credit", args=[d.slug, "discovered", d.watchtower.pk]),
        ),
        P("map-xp", "alice", _c("map:xp")),
        P("map-print", "alice", _c("map:print", "map.pk")),
        # quests
        P("quests-index", "alice", _c("quests:index")),
        P("quests-detail", "alice", _c("quests:detail", "quest.pk")),
        P("quests-manage", "gm", _c("quests:manage")),
        P("quests-create", "gm", _c("quests:create")),
        P("quests-edit", "gm", _c("quests:edit", "quest.pk")),
        P(
            "quests-create-modal",
            "gm",
            _c("downtime:agenda_add"),
            action="quests-create-modal",
            modal_url=_c("quests:create"),
        ),
        # agent access
        P("agent-index", "gm", _c("agent_access:index")),
        P("agent-connections", "gm", _c("agent_access:connections")),
        P("agent-help", "gm", _c("agent_access:help")),
        P("agent-batches", "gm", _c("agent_access:batches")),
        P("agent-batch-detail", "gm", _c("agent_access:batch_detail", "batch.pk")),
        P("agent-proposed-items", "club_admin", _c("agent_access:proposed_items")),
        P(
            "agent-proposed-item-detail",
            "club_admin",
            _c("agent_access:proposed_item_detail", "proposed_item.pk"),
        ),
        P(
            "agent-parcel-review",
            "gm_only",
            _c("agent_access:change_detail", "parcel_change.pk"),
        ),
        P("agent-changes", "club_admin", _c("agent_access:changes")),
        P(
            "agent-change-retire-replace",
            "club_admin",
            _c("agent_access:change_detail", "retire_replace_change.pk"),
        ),
        P(
            "agent-change-detail",
            "club_admin",
            _c("agent_access:change_detail", "proposed_change.pk"),
        ),
        P("agent-bundle-detail", "club_admin", _c("agent_access:bundle_detail", "bundle.pk")),
        # --- Added for the U84 audit: every other GET page, and role variants ---
        # auth
        P("password-change-done", "alice", lambda d: reverse("password_change_done")),
        # characters. Alice has characters, so `mine` redirects for her.
        P("characters-mine-empty", "gm_only", _c("characters:mine")),
        P("characters-slips-print", "alice", _c("characters:slips_print")),
        P(
            "characters-slips-print-aria",
            "alice",
            lambda d: reverse("characters:slips_print", args=[d.slug]) + f"?characters={d.aria.pk}",
        ),
        P(
            "characters-print-item-choose",
            "alice",
            _c("characters:print_item", "aria.pk", "owned_item.pk"),
        ),
        P(
            "print-session-pack-modal",
            "alice",
            _c("accounts:player_dashboard"),
            action="print_session_pack_modal",
            modal_url=_c("accounts:print_session_pack_modal", "aria.pk"),
        ),
        P(
            "characters-print-item-full",
            "alice",
            lambda d: (
                reverse("characters:print_item", args=[d.slug, d.aria.pk, d.owned_item.pk])
                + "?layout=full"
            ),
        ),
        P(
            "characters-print-item-grid",
            "alice",
            lambda d: (
                reverse("characters:print_item", args=[d.slug, d.aria.pk, d.owned_item.pk])
                + "?layout=grid"
            ),
        ),
        P(
            "characters-print-items-per-item",
            "alice",
            lambda d: reverse("characters:print_items", args=[d.slug, d.aria.pk]) + "?copies=item",
        ),
        P(
            "characters-print-item-grid-per-item",
            "alice",
            lambda d: (
                reverse("characters:print_item", args=[d.slug, d.aria.pk, d.owned_item.pk])
                + "?layout=grid&copies=item"
            ),
        ),
        P("characters-junk", "alice", _c("characters:junk", "aria.pk", "torch.pk")),
        P("characters-stall-sale", "alice", _c("characters:stall_item", "aria.pk", "torch.pk")),
        P(
            "characters-junk-modal",
            "alice",
            lambda d: _c("characters:detail", "aria.pk")(d) + "?tab=inventory",
            action="junk_modal",
            modal_url=_c("characters:junk", "aria.pk", "torch.pk"),
        ),
        P(
            "xp_adjust_modal",
            "alice",
            _c("characters:detail", "aria.pk"),
            action="xp_adjust_modal",
            modal_url=_c("characters:xp_adjust", "aria.pk"),
        ),
        P(
            "characters-archive-modal",
            "alice",
            _c("characters:detail", "aria.pk"),
            action="archive_modal",
            modal_url=_c("characters:archive", "aria.pk"),
        ),
        P(
            "characters-unarchive-modal",
            "alice",
            _c("characters:detail", "old_brannoc.pk"),
            action="unarchive_modal",
            modal_url=_c("characters:unarchive", "old_brannoc.pk"),
        ),
        P("characters-note", "alice", _c("characters:note", "aria.pk", "torch.pk")),
        P(
            "characters-note-modal",
            "alice",
            lambda d: _c("characters:detail", "aria.pk")(d) + "?tab=inventory",
            action="note_modal",
            modal_url=_c("characters:note", "aria.pk", "torch.pk"),
        ),
        P(
            "characters-consume-modal",
            "alice",
            lambda d: _c("characters:detail", "aria.pk")(d) + "?tab=inventory",
            action="consume_modal",
            modal_url=_c("characters:player_consume", "aria.pk", "owned_item.pk"),
        ),
        # shops
        P("shops-stall-borin", "alice", _c("shops:player_shop", "borin.pk")),
        P("shops-stall-own", "bob", _c("shops:player_shop", "borin.pk")),
        P("shops-stall-buy", "alice", _c("shops:player_shop_buy", "borin.pk", "torch.pk")),
        P(
            "shops-stall-buy-modal",
            "alice",
            _c("shops:player_shop", "borin.pk"),
            action="stall_buy_modal",
            modal_url=_c("shops:player_shop_buy", "borin.pk", "torch.pk"),
        ),
        P("shops-sell-junk", "alice", _c("shops:sell_junk", "caravan.pk")),
        P(
            "shops-sell-junk-modal",
            "alice",
            _c("shops:detail", "caravan.pk"),
            action="sell_junk_modal",
            modal_url=_c("shops:sell_junk", "caravan.pk"),
        ),
        P(
            "shops-sell-modal",
            "alice",
            _c("shops:detail", "caravan.pk"),
            action="sell_modal",
            modal_url=_c("shops:sell_item", "caravan.pk", "owned_item.pk"),
        ),
        # items
        P("items-references", "gm", _c("items:references")),
        P("items-spell-scrolls", "club_admin", _c("items:spell_scrolls")),
        P(
            "items-where-to-buy-modal",
            "alice",
            _c("items:index"),
            action="where_to_buy_modal",
            modal_url=_c("items:where_to_buy", "item.pk"),
        ),
        P(
            "items-details-modal",
            "alice",
            _c("items:index"),
            action="details_modal",
            modal_url=_c("items:details_modal", "item.pk"),
        ),
        # downtime
        P("downtime-requests-alice", "alice", _c("downtime:requests")),
        P("downtime-requests-gm-only", "gm_only", _c("downtime:requests")),
        P("downtime-request-new", "alice", _c("downtime:request_new")),
        P("downtime-points-award", "gm_only", _c("downtime:points_award")),
        P("downtime-result", "alice", _c("downtime:result", "result.pk")),
        P("downtime-replay", "alice", _c("downtime:replay", "result.pk")),
        P("downtime-action", "alice", _c("downtime:action", "bakery.pk")),
        P("downtime-action-edit", "gm", _c("downtime:action_edit", "bakery.pk")),
        P("downtime-adventure-builder", "club_admin", _adventure_builder, widths=(390,)),
        P("downtime-agenda-add", "gm", _c("downtime:agenda_add")),
        P("downtime-agenda-action-edit", "gm", _c("downtime:agenda_action_edit", "bakery.pk")),
        P(
            "downtime-agenda-add-modal",
            "gm",
            _c("downtime:agenda"),
            action="agenda_add_modal",
            # The "+" trigger is hidden at 390 px (the agenda is a list there).
            widths=(1280,),
            audit_widths=(1920, 1280, 768),
            modal_url=_c("downtime:agenda_add"),
        ),
        # newsletter
        P("newsletter-archive", "alice", _c("newsletter:archive")),
        P("newsletter-issue", "alice", _c("newsletter:issue", "newsletter_issue.pk")),
        # play sessions
        P("play-sessions-detail", "gm", _c("play_sessions:session_detail", "play_session.pk")),
        P(
            "play-sessions-detail-player",
            "alice",
            _c("play_sessions:session_detail", "play_session.pk"),
        ),
        P(
            "play-sessions-improved-initiative",
            "gm",
            _c("play_sessions:initiative_picker", "play_session.pk"),
        ),
        P("rumour-board", "gm", _c("play_sessions:rumour_board")),
        P("rumour-board-player", "alice", _c("play_sessions:rumour_board")),
        P("play-sessions-report", "club_admin", _c("play_sessions:report")),
        P("play-sessions-settings", "club_admin", _c("play_sessions:settings")),
        # map
        P(
            "map-visits",
            "gm",
            lambda d: reverse(
                "map:visits", args=[d.slug, d.map.pk, d.location.tile.q, d.location.tile.r]
            ),
        ),
        P("map-found", "gm", _c("map:found", "location.pk")),
        P(
            "map-credit",
            "gm",
            lambda d: reverse("map:credit", args=[d.slug, d.location.pk, "discovered"]),
        ),
        # inbox gives
        P("accounts-message-give-items", "gm", _c("accounts:message_give_items", "message.pk")),
        P("accounts-message-give-map", "gm", _c("accounts:message_give_map", "message.pk")),
        P(
            "accounts-message-status-confirm",
            "gm",
            lambda d: reverse(
                "accounts:message_status_confirm", args=[d.slug, d.message.pk, "handled"]
            ),
        ),
        P(
            "inbox-give-items-modal",
            "gm",
            _c("accounts:message_inbox"),
            action="give_items_modal",
            modal_url=_c("accounts:message_give_items", "message.pk"),
        ),
        P(
            "inbox-status-modal",
            "gm",
            _c("accounts:message_inbox"),
            action="status_modal",
            modal_url=lambda d: reverse(
                "accounts:message_status_confirm", args=[d.slug, d.message.pk, "handled"]
            ),
        ),
        # newer pages: join, goals, parcels, wrap-up, invite links, search
        P("home-anon", "anon", lambda d: reverse("home")),
        P("join", "anon", lambda d: reverse("join", args=[d.invite_link.token])),
        P(
            "join-new-account",
            "anon",
            lambda d: reverse("join_new_account", args=[d.invite_link.token]),
        ),
        P("join-waiting", "joiner", lambda d: reverse("join", args=[d.invite_link.token])),
        P("join-check-email", "joiner_new", lambda d: reverse("join", args=[d.invite_link.token])),
        P("characters-guided", "alice", _c("characters:guided")),
        P(
            "characters-guided-details",
            "alice",
            lambda d: (
                reverse("characters:guided_details", args=[d.slug])
                + "?name=Rowan+Ashby&pronouns=they%2Fthem"
            ),
        ),
        P("goals-index", "alice", _c("goals:index")),
        P("goals-detail", "alice", _c("goals:detail", "goal.pk")),
        P("goals-new-reward-action", "gm", _c("goals:new_reward_action", "goal.pk")),
        P("goals-create", "gm", _c("goals:create")),
        P("goals-edit", "gm", _c("goals:edit", "goal.pk")),
        P("goals-close", "gm", _c("goals:close", "goal.pk")),
        P("starting-equipment-choices", "bob", _c("starting_equipment:choices", "borin.pk")),
        P("characters-starting-reveal", "alice", _c("characters:starting_reveal", "wren.pk")),
        P(
            "play-sessions-detail-haul",
            "gm",
            _c("play_sessions:session_detail", "wrapped_session.pk"),
        ),
        P(
            "play-sessions-detail-haul-player",
            "alice",
            _c("play_sessions:session_detail", "wrapped_session.pk"),
        ),
        P("invites-links", "club_admin", _c("invites:links")),
        P("invites-link-poster", "club_admin", _c("invites:link_poster", "invite_link.pk")),
        P("invites-requests", "club_admin", _c("invites:requests")),
        P("review-inbox", "gm", _c("accounts:review_inbox")),
        P("play-sessions-guest-wrapup", "bob", lambda d: d.guest_wrapup),
        P("play-sessions-table-update", "gm", table_update_url),
        P("play-sessions-table-update-club-admin", "club_admin", table_update_url),
        P(
            "play-sessions-wrapup-tables",
            "gm",
            _c("play_sessions:wrapup_tables", "wrapped_session.pk"),
        ),
        P("play-sessions-wrapup", "gm", _c("play_sessions:wrapup", "play_session.pk")),
        P(
            "rewards-request-new",
            "alice",
            lambda d: (
                reverse("rewards:request_new", args=[d.slug, d.aria.pk])
                + f"?session={d.reward_session.pk}"
            ),
        ),
        P("rewards-character", "alice", _c("rewards:character_rewards", "aria.pk")),
        P("rewards-grant", "gm", _c("rewards:grant", "open_reward_request.pk")),
        P(
            "rewards-decline-modal",
            "gm",
            lambda d: reverse("accounts:message_inbox", args=[d.slug]) + "?kind=reward_request",
            action="reward_decline_modal",
            modal_url=_c("rewards:decline", "open_reward_request.pk"),
        ),
        P("play-sessions-wrapup-rewards", "gm", _c("play_sessions:wrapup", "reward_session.pk")),
        P(
            "play-sessions-detail-rewards",
            "gm",
            _c("play_sessions:session_detail", "reward_session.pk"),
        ),
        P("ledger-parcels", "gm", _c("ledger:parcels")),
        P("ledger-parcel-create", "gm", _c("ledger:parcel_create")),
        P("ledger-parcel-edit", "gm", _c("ledger:parcel_edit", "parcel.pk")),
        P("items-sheet-grid", "gm", _c("items:sheet_grid")),
        P("items-sheet-import", "gm", _c("items:sheet_import_csv")),
        P(
            "command-palette-search",
            "alice",
            _c("shops:index"),
            action="search_open",
            widths=(1280,),
            modal_url=lambda d: reverse("accounts:search", args=[d.slug]) + f"?q={SEARCH_QUERY}",
        ),
        # Quest turn-in is NOT a modal: it is an inline card with a POST form on the quest
        # detail page, so `quests-detail` already captures it.
    ]

    # Role variants. A page that a role cannot reach (403) is left out.
    for role, suffix in (("gm_only", "gm-only"), ("club_admin", "club-admin")):
        pages += [
            P(f"club-home-{suffix}", role, lambda d: reverse("club_home", args=[d.slug])),
            P(f"home-{suffix}", role, lambda d: reverse("your_clubs")),
            P(f"items-index-{suffix}", role, _c("items:index")),
            P(f"items-detail-{suffix}", role, _c("items:detail", "item.pk")),
            P(f"shops-index-{suffix}", role, _c("shops:index")),
            P(f"shops-detail-caravan-{suffix}", role, _c("shops:detail", "caravan.pk")),
            P(f"quests-index-{suffix}", role, _c("quests:index")),
            P(f"quests-detail-{suffix}", role, _c("quests:detail", "quest.pk")),
            P(f"downtime-play-{suffix}", role, lambda d: reverse("downtime:play", args=[d.slug])),
            P(f"map-index-{suffix}", role, _c("map:index")),
            P(f"map-detail-{suffix}", role, _c("map:detail", "map.pk")),
            P(f"ledger-index-{suffix}", role, _c("ledger:index")),
        ]
    # Player dashboard (only for players, not GMs/admins)
    for role in ("alice", "bob"):
        pages += [
            P(
                f"dashboard-{role}",
                role,
                lambda d: reverse("accounts:player_dashboard", args=[d.slug]),
            ),
        ]
    pages += [
        P("characters-index-gm-only", "gm_only", _c("characters:index")),
        P("characters-detail-gm-only", "gm_only", _c("characters:detail", "aria.pk")),
        P("agent-index-gm-only", "gm_only", _c("agent_access:index")),
        P("agent-batches-gm-only", "gm_only", _c("agent_access:batches")),
        P("accounts-index-club-admin", "club_admin", _c("accounts:index")),
        P(
            "people-roles-modal",
            "club_admin",
            _c("accounts:index"),
            action="roles_modal",
            modal_url=lambda d: reverse(
                "accounts:member_roles", args=[d.slug, d.alice_membership.pk]
            ),
        ),
        P("accounts-message-inbox-club-admin", "club_admin", _c("accounts:message_inbox")),
        P("shops-manage-list-club-admin", "club_admin", _c("shops:manage_list")),
        P("shops-street-editor", "club_admin", _c("shops:street_editor")),
        P("quests-manage-club-admin", "club_admin", _c("quests:manage")),
        P("downtime-agenda-club-admin", "club_admin", _c("downtime:agenda")),
        P(
            "mail-log-club-admin",
            "club_admin",
            _c("mail:log"),
            widths=(1280, 390),
            audit_widths=(1280, 390),
        ),
        P("mail-change-email", "alice", _c("mail:change_email")),
        P("mail-reminder-settings", "club_admin", _c("mail:reminder_settings")),
        P("player-items-review", "club_admin", _c("player_items:review")),
        P(
            "player-items-promote",
            "club_admin",
            _c("player_items:review"),
            action="promote_modal",
            modal_url=lambda d: reverse("player_items:promote", args=[d.slug, "moonberry tart"]),
        ),
    ]
    names = [p.name for p in pages]
    assert len(names) == len(set(names)), "duplicate page names"
    return pages


PAGES = _build_pages()

"""Dashboard provider system for extensible dashboard widgets."""

from abc import ABC
from typing import TYPE_CHECKING

from django.db.models import Exists, OuterRef
from django.http import HttpRequest
from django.urls import reverse
from django.utils.text import Truncator

from accounts.features import feature_enabled
from accounts.models import Message
from accounts.scoping import club_queryset
from core.request_memo import memo
from downtime import services as downtime_services
from items.magic_types import MagicType
from items.models import Item, ItemTag
from ledger.models import LedgerEntry
from ledger.services import available_items
from map.models import HexMap
from map.services import get_uncredited_tiles
from play_sessions.core import club_today
from player_characters import life
from player_characters.junk import get_junk_summary
from player_characters.life import inventory_lock_reason, inventory_lock_url
from player_characters.player_shop import for_sale_count
from player_characters.sheet import coin_summary
from player_items.models import PlayerNotice

if TYPE_CHECKING:
    from player_characters.models import Character


# Provider-to-feature map: provider key -> feature key.
# Providers not listed here are always on.
PROVIDER_FEATURES: dict[str, str] = {
    "player_shop": "shops",
    "map": "map",
    "next_session": "sessions",
    "last_session": "sessions",
    "newsletter": "newsletter",
    "goal": "goals",
    "session_day": "sessions",
}


def provider_enabled(provider, club) -> bool:
    """Return True if a dashboard provider's feature is enabled for the club.

    Providers not in ``PROVIDER_FEATURES`` are always on.
    """
    feature_key = PROVIDER_FEATURES.get(provider.key)
    if feature_key is None:
        return True
    return feature_enabled(club, feature_key)


def is_magic_consumable(item: Item) -> bool:
    """Return True when the item's magic type is Potion or Scroll."""
    return item.magic_type in (MagicType.POTION, MagicType.SCROLL)


def is_consumable(item: Item) -> bool:
    """Check if item is consumable.

    An item is consumable when its magic type is Potion or Scroll, or when it
    has a tag named "consumable" (ignoring case). Quantity never decides.
    """
    if is_magic_consumable(item):
        return True
    return any(tag.name.lower() == "consumable" for tag in item.tags.all())


def build_header_stats(character: "Character", club=None) -> dict:
    """Build header stats dict: coins, downtime, junk count/value, unread messages, lock info.

    ``club`` is optional; when None (e.g. character preview JSON), all
    feature flags default to True.
    """
    coin_sum = coin_summary(character)
    downtime_balance = downtime_services.balance(character)
    summary = get_junk_summary(character)

    show_downtime = feature_enabled(club, "downtime") if club is not None else True
    shops_on = feature_enabled(club, "shops") if club is not None else True
    show_junk = shops_on and summary["count"] > 0

    # Lock info: only when character can act (not dead/archived)
    lock_reason = ""
    lock_url = ""
    if character is not None and life.can_act(character):
        lock_reason = inventory_lock_reason(character)
        if lock_reason:
            lock_url = inventory_lock_url(character)

    return {
        "coin_summary": coin_sum,
        "downtime_balance": downtime_balance,
        "junk_count": summary["count"],
        "junk_value": summary["value"],
        "show_downtime": show_downtime,
        "show_junk": show_junk,
        "inventory_lock_reason": lock_reason,
        "inventory_lock_url": lock_url,
    }


class BaseDashboardProvider(ABC):
    """Base class for dashboard providers with common utilities."""

    key: str
    order: int
    template: str

    def get_context(self, request: HttpRequest, club, character, membership) -> dict:
        """Return context for this provider's template. Must be implemented by subclasses."""
        raise NotImplementedError

    def should_show(self, request: HttpRequest, club, character, membership) -> bool:
        """Whether to render this provider for the current user. Default: always show."""
        return True


class HeaderDashboardProvider(BaseDashboardProvider):
    """Dashboard header stats: coins, downtime, junk count/value, messages."""

    key = "header"
    order = 0
    template = "accounts/_dashboard_header_stats.html"

    def get_context(self, request: HttpRequest, club, character, membership) -> dict:
        return {**build_header_stats(character, club=club), "character": character}


# =============================================================================
# Existing Providers (from original dashboard_providers.py)
# =============================================================================


class NoticesDashboardProvider(BaseDashboardProvider):
    """Undismissed notices for the membership (item promote/merge/match)."""

    key = "notices"
    order = 2
    template = "accounts/_dashboard_notices.html"

    def get_context(self, request: HttpRequest, club, character, membership) -> dict:
        from play_sessions.table_updates import notice_link
        from rewards.views_rewards import moment_kind

        notices = list(
            PlayerNotice.objects.for_club(club)
            .filter(membership=membership, dismissed_at__isnull=True)
            .select_related("character", "table_update__table__session__club")
        )
        for notice in notices:
            notice.moment_kind = moment_kind(notice)
            notice.table_link = notice_link(notice)
        return {"notices": notices, "club": club}

    def should_show(self, request: HttpRequest, club, character, membership) -> bool:
        # Always render so the card stays in the DOM after the last dismiss.
        # The template sets `hidden` when there are no notices on load.
        return True


class ConsumablesDashboardProvider(BaseDashboardProvider):
    """Provides 'Consumables' section with 'Use 1' buttons for consumable items."""

    key = "consumables"
    order = 8
    template = "accounts/_dashboard_consumables.html"

    def _consumable_rows(self, character) -> list[tuple[Item, int]]:
        key = ("consumable_rows", character.pk)
        return list(memo(key, lambda: self._build_consumable_rows(character)))

    def _build_consumable_rows(self, character) -> list[tuple[Item, int]]:
        """Return list of (item, quantity) for consumable items the character has.

        Loads all items in a single query and filters to consumables.
        Preserves the iteration order of available_items.
        """
        have = available_items(character)
        if not have:
            return []

        # Filter to items with qty > 0 and collect their pks
        item_ids = [item_id for item_id, qty in have.items() if qty > 0]
        if not item_ids:
            return []

        # Single query to load all items. The tag test is a subquery, so no tag rows load.
        # It matches `is_consumable`: a tag named "consumable", ignoring case.
        tagged = ItemTag.objects.filter(items=OuterRef("pk"), name__iexact="consumable")
        items = Item.objects.filter(pk__in=item_ids).annotate(has_consumable_tag=Exists(tagged))
        item_map = {item.pk: item for item in items}

        # Build result preserving order of have
        rows = []
        for item_id, qty in have.items():
            if qty <= 0:
                continue
            item = item_map.get(item_id)
            if item and (item.has_consumable_tag or is_magic_consumable(item)):
                rows.append((item, qty))
        return rows

    def get_context(self, request: HttpRequest, club, character, membership) -> dict:
        rows = self._consumable_rows(character)
        consumable_items = [
            {
                "item": item,
                "quantity": qty,
                "consume_partial_url": reverse(
                    "accounts:consumable_consume_partial",
                    args=[club.slug, item.pk],
                ),
            }
            for item, qty in rows
        ]
        return {"consumable_items": consumable_items}

    def should_show(self, request: HttpRequest, club, character, membership) -> bool:
        return bool(self._consumable_rows(character))


# =============================================================================
# Providers migrated from dashboard.py
# =============================================================================


class MessagesDashboardProvider(BaseDashboardProvider):
    """Message admins and unread count (for admin messages)."""

    key = "messages"
    order = 6
    template = "accounts/_dashboard_messages.html"

    def get_context(self, request: HttpRequest, club, character, membership) -> dict:
        message_items = [
            {
                "label": "Message admins",
                "url": reverse("accounts:message_new", args=[club.slug]),
                "icon": "pencil",
                "subtext": "Send a message to a club admin",
            },
        ]
        if character is not None and life.can_act(character):
            message_items.append(
                {
                    "label": "Ask for missing rewards",
                    "url": reverse("rewards:request_new", args=[club.slug, character.pk]),
                    "icon": "gift",
                    "subtext": "Loot, XP or points you earned in play",
                }
            )

        return {
            "message_items": message_items,
        }


def _uncredited_tiles(club, character):
    """Uncredited tiles, worked out once per request for the map card."""
    return memo(
        ("get_uncredited_tiles", club.pk, character.pk),
        lambda: get_uncredited_tiles(club, character),
    )


class SessionDayDashboardProvider(BaseDashboardProvider):
    """Session day card for a guest GM with an open table."""

    key = "session_day"
    order = 4
    template = "play_sessions/_session_day_dashboard.html"

    def _day(self, request, club):
        from accounts.session_desk import memo_session_day
        from play_sessions.table_access import guest_tables

        tables = list(guest_tables(request.user, club))
        if not tables:
            return None
        sessions = [table.session for table in tables]
        return memo_session_day(request.user, club, sessions, key="guest")

    def get_context(self, request: HttpRequest, club, character, membership) -> dict:
        return {"day": self._day(request, club)}

    def should_show(self, request: HttpRequest, club, character, membership) -> bool:
        return self._day(request, club) is not None


class MapDashboardProvider(BaseDashboardProvider):
    """Map section with Request map credit shortcut for uncredited visits."""

    key = "map"
    order = 5
    template = "accounts/_dashboard_map.html"

    def get_context(self, request: HttpRequest, club, character, membership) -> dict:
        result = _uncredited_tiles(club, character)

        # Build map items for the template (always show all maps)
        all_maps = HexMap.objects.for_club(club).order_by("name")
        map_items = [
            {
                "label": m.name,
                "url": reverse("map:detail", args=[club.slug, m.pk]),
                "icon": "map",
                "subtext": "View map",
            }
            for m in all_maps
        ]
        if not map_items:
            map_items.append(
                {
                    "label": "Map",
                    "url": reverse("map:index", args=[club.slug]),
                    "icon": "map",
                    "subtext": "No maps yet",
                }
            )

        # Build request URL for the first map with uncredited tiles
        request_url = None
        if result.first_map:
            base_url = reverse("map:detail", args=[club.slug, result.first_map.pk])
            # Pre-filter to this character's visits
            request_url = f"{base_url}?characters={character.pk}&view=mine"

        return {
            "maps": all_maps,
            "map_items": map_items,
            "maps_data": result.maps_data,
            "total_uncredited": result.total_uncredited,
            "request_url": request_url,
        }

    def should_show(self, request: HttpRequest, club, character, membership) -> bool:
        result = _uncredited_tiles(club, character)
        return result.total_uncredited > 0


PLAYER_MESSAGE_STATUS_WORDS = {
    Message.Status.OPEN: "Waiting for a reply",
    Message.Status.HANDLED: "Answered",
    Message.Status.CLOSED: "Closed",
}


class MyMessagesDashboardProvider(BaseDashboardProvider):
    """Dashboard widget showing player's sent messages with status."""

    key = "my_messages"
    order = 7
    template = "accounts/_dashboard_my_messages.html"

    def get_context(self, request: HttpRequest, club, character, membership) -> dict:
        messages = self._messages(request, club, membership)

        message_rows = []
        for msg in messages:
            # Subject: first 50 chars of body or "Message to Admins"
            subject = Truncator(msg.body).chars(50)
            if not subject:
                subject = "Message to Admins"

            # Admin note preview (if handled/closed)
            admin_note_preview = None
            if msg.reply or msg.status in (Message.Status.HANDLED, Message.Status.CLOSED):
                admin_note_preview = self._get_admin_note_preview(msg)

            message_rows.append(
                {
                    "message": msg,
                    "subject": subject,
                    "sent_date": msg.created,
                    "status": msg.status,
                    "status_display": PLAYER_MESSAGE_STATUS_WORDS.get(
                        msg.status, msg.get_status_display()
                    ),
                    "admin_note_preview": admin_note_preview,
                    "detail_url": reverse("accounts:message_detail", args=[club.slug, msg.pk]),
                }
            )

        return {
            "message_rows": message_rows,
        }

    def should_show(self, request: HttpRequest, club, character, membership) -> bool:
        return bool(self._messages(request, club, membership))

    def _messages(self, request, club, membership):
        return memo(
            ("my_messages", club.pk, membership.pk),
            lambda: list(
                club_queryset(request, Message)
                .filter(sender=membership)
                .select_related("character")
                .order_by("-created")[:20]
            ),
        )

    def _get_admin_note_preview(self, message):
        """Get a preview of admin response from the message."""
        if message.reply:
            return f"Reply: {Truncator(message.reply).chars(80)}"
        if message.granted_entries.exists():
            return "Admin response: items/coins granted"
        if message.granted_visits.exists():
            return "Admin response: map visit granted"
        if message.granted_credits.exists():
            return "Admin response: map credit granted"
        if message.granted_found_marks.exists():
            return "Admin response: map discovery granted"
        if message.status == Message.Status.CLOSED:
            return "Closed by a club admin"
        return "Admin handled this message"


# =============================================================================
# Providers migrated from dashboard_shop.py
# =============================================================================


class PlayerShopDashboardProvider(BaseDashboardProvider):
    """Player shop status (conditional)."""

    key = "player_shop"
    order = 7
    template = "accounts/_dashboard_player_shop.html"

    def get_context(self, request: HttpRequest, club, character, membership) -> dict:
        # Only show if character has shop_open = True
        if not character.shop_open:
            return {"shop_open": False}

        # Count listed items
        listed_count = for_sale_count(character)

        # Count today's sales (player_shop ledger entries where character is the seller)
        today = club_today(club)
        recent_sales = (
            LedgerEntry.objects.for_club(club)
            .filter(
                character=character,
                kind=LedgerEntry.Kind.PLAYER_SHOP,
                date=today,
            )
            .count()
        )

        # Manage link goes to character detail (where shop toggle lives)
        manage_url = (
            reverse("characters:detail", args=[club.slug, character.pk])
            + "?tab=inventory#sheet-stall"
        )

        return {
            "shop_open": True,
            "listed_count": listed_count,
            "recent_sales": recent_sales,
            "manage_url": manage_url,
        }

    def should_show(self, request: HttpRequest, club, character, membership) -> bool:
        return character.shop_open


# =============================================================================
# New contextual action card providers (Story: Enhanced Dashboard)
# =============================================================================


# =============================================================================
# Registration System
# =============================================================================

_providers: dict[str, BaseDashboardProvider] = {}


def register_provider(provider: BaseDashboardProvider) -> None:
    """Register a dashboard provider."""
    _providers[provider.key] = provider


def get_providers() -> list[BaseDashboardProvider]:
    """Get all registered providers sorted by order."""
    return sorted(_providers.values(), key=lambda p: p.order)


def get_provider(key: str) -> BaseDashboardProvider | None:
    """Get a specific provider by key."""
    return _providers.get(key)

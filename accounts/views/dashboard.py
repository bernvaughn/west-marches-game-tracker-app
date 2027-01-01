"""Player dashboard view: contextual quick actions for between-session tasks."""

from collections import defaultdict

from django.db.models import (
    BigIntegerField,
    F,
    IntegerField,
    OuterRef,
    Prefetch,
    Subquery,
    Value,
    prefetch_related_objects,
)
from django.db.models.functions import Concat, TruncDate
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.utils import timezone

from accounts.dashboard_providers import (
    build_header_stats,
    get_provider,
    get_providers,
    provider_enabled,
)
from accounts.features import feature_enabled
from accounts.permissions import club_member_required, is_club_admin, is_game_master
from accounts.scoping import club_get_object_or_404, club_queryset
from downtime.models import DowntimePointEntry
from ledger.lines import merged_items
from ledger.models import LedgerEntry, LedgerLine
from play_sessions.core import club_zone
from play_sessions.models import SessionWrapup, WrapupXP
from play_sessions.rsvp_awards import rsvp_points_for
from play_sessions.upcoming import upcoming_sessions
from player_characters.classes import prefetch_classes
from player_characters.models import Character, CharacterAddedClass
from player_characters.selection import selected_character
from player_characters.selector_context import all_characters_selector_context
from player_characters.sheet import xp_progress

# =============================================================================
# Dashboard Context Building (Uses Unified Provider System)
# =============================================================================

# Providers whose cards lead the dashboard, after the character card and before
# the awards. Kept in display order; the rest keep their provider order in the grid.
LEAD_PROVIDER_KEYS = ("ready", "saving", "next_session")


def _with_classes(character):
    """Load the class rows on the character, so class_summary is query free."""
    prefetch_related_objects(
        [character],
        Prefetch(
            "added_classes",
            queryset=CharacterAddedClass.objects.select_related("character_class"),
        ),
    )
    return character


def _prepare_character(request, club, character):
    """Load what every card reads, in grouped queries.

    ``selected_character`` is club scoped, so ``club`` is the character's own club.
    Setting it spares ``_load_build`` a club lookup. The selector context primes
    the coin, downtime and junk lookups of all owned characters in one pass, and
    the top bar and the header share it.
    """
    character = _with_classes(character)
    character.club = club
    all_characters_selector_context(request)
    return character


def _get_dashboard_context(request, club, character, membership):
    """Build the context dictionary for the player dashboard using providers."""
    header_provider = get_provider("header")
    header_ctx = {}
    if header_provider is not None:
        header_ctx = header_provider.get_context(request, club, character, membership)

    providers = []
    for provider in get_providers():
        if provider.key == "header":
            continue
        if not provider_enabled(provider, club):
            continue
        if provider.should_show(request, club, character, membership):
            ctx = provider.get_context(request, club, character, membership)
            providers.append(
                {
                    "key": provider.key,
                    "order": provider.order,
                    "template": provider.template,
                    "ctx": ctx,
                }
            )

    recent = _recent_awards(character)

    # Pull the lead providers out of the grid so they render first, in the
    # LEAD_PROVIDER_KEYS order. The rest keep their provider order in the grid.
    lead_providers = [
        provider for key in LEAD_PROVIDER_KEYS for provider in providers if provider["key"] == key
    ]
    dashboard_providers = [
        provider for provider in providers if provider["key"] not in LEAD_PROVIDER_KEYS
    ]

    return {
        "character": character,
        "membership": membership,
        "lead_providers": lead_providers,
        "dashboard_providers": dashboard_providers,
        "xp_progress": xp_progress(character),
        "recent_awards": recent,
        "header_stats": header_ctx,
        **header_ctx,
    }


def _recent_awards(character, limit=5):
    """Merge ledger awards, downtime points and session XP for a character.

    Returns up to `limit` items, newest first, each a dict with keys:
    date, created, pk, kind, coins, items, points, xp, note.
    """
    ledger_entries = (
        LedgerEntry.objects.filter(
            character=character,
            kind__in=[
                LedgerEntry.Kind.AWARD,
                LedgerEntry.Kind.QUEST_REWARD,
                LedgerEntry.Kind.ADJUSTMENT,
                LedgerEntry.Kind.REVERSAL,
            ],
        )
        .prefetch_related(Prefetch("lines", queryset=LedgerLine.objects.select_related("item")))
        .order_by("-created", "-id")[:limit]
    )

    # Fetch points and session XP together within the dashboard query budget.
    downtime = (
        DowntimePointEntry.objects.filter(character=character, kind=DowntimePointEntry.Kind.AWARD)
        .order_by()
        .values(
            "pk",
            "created",
            "date",
            "note",
            points=F("delta"),
            xp=Value(None, output_field=IntegerField()),
            loot_id=Value(None, output_field=BigIntegerField()),
        )
    )
    # A wrap-up has at most one loot entry per character. Share that row
    # so the two-row card can show points, XP and loot from the same session.
    loot = SessionWrapup.ledger_entries.through.objects.filter(
        sessionwrapup_id=OuterRef("wrapup_id"), ledgerentry__character=character
    )
    xp_awards = (
        WrapupXP.objects.filter(character=character, wrapup__undone_at__isnull=True, amount__gt=0)
        .order_by()
        .values(
            "pk",
            created=F("wrapup__created"),
            date=TruncDate("wrapup__session__starts_at", tzinfo=club_zone(character.club)),
            note=Concat(Value("Wrap-up: "), "wrapup__session__title"),
            points=Value(None, output_field=IntegerField()),
            xp=F("amount"),
            loot_id=Subquery(loot.values("ledgerentry_id")[:1]),
        )
    )
    # Each XP row that joins loot can displace one standalone award.
    entries = downtime.union(xp_awards, all=True).order_by("-created", "-pk")[: 2 * limit]
    awards = []
    xp_by_entry = {}
    for row in entries:
        loot_id = row.pop("loot_id")
        if loot_id is not None:
            xp_by_entry[loot_id] = row["xp"]
            continue
        awards.append(
            {
                **row,
                "kind": "xp" if row["xp"] else "downtime",
                "coins": 0,
                "items": [],
            }
        )

    for entry in ledger_entries:
        coins = sum(line.coins for line in entry.lines.all())
        items = [(item.name, qty) for item, qty in merged_items(entry.lines.all())]
        awards.append(
            {
                "date": entry.date,
                "created": entry.created,
                "pk": entry.pk,
                "kind": "ledger",
                "coins": coins,
                "items": items,
                "points": None,
                "xp": xp_by_entry.get(entry.pk),
                "note": entry.note,
            }
        )

    # Sort by (created, pk) descending; newest first.
    awards.sort(key=lambda a: (a["created"], a["pk"]), reverse=True)

    return awards[:limit]


def _welcome_context(request):
    """Context for the welcome card shown to a member with no character."""
    club = request.club
    membership = request.membership
    sessions_on = feature_enabled(club, "sessions")
    next_session = None
    if sessions_on:
        rows = upcoming_sessions(club, timezone.now(), membership, 3)["sessions"]
        next_session = next((row for row in rows if not row["cancelled"]), None)
    rsvp_points = None
    if next_session and next_session["can_rsvp"] and feature_enabled(club, "downtime"):
        rsvp_points = rsvp_points_for(club) or None
    return {
        "club": club,
        "membership": membership,
        "rsvp_points": rsvp_points,
        "sessions_on": sessions_on,
        "shops_on": feature_enabled(club, "shops"),
        "next_session": next_session,
        "rsvp_next": request.path + "#welcome-next-session",
    }


@club_member_required
def player_dashboard(request, club_slug):
    """Player dashboard with contextual quick actions for between-session tasks."""
    club = request.club
    membership = request.membership
    character = selected_character(request)

    # If user is GM or admin with no selected character, redirect to club home
    is_gm_or_admin = is_game_master(request.user, club) or is_club_admin(request.user, club)
    if is_gm_or_admin and character is None:
        return redirect("club_home", club_slug=club.slug)

    # If no character selected, show the select list or the welcome card
    if character is None:
        characters = prefetch_classes(membership.characters.all())
        if not characters:
            return render(request, "accounts/dashboard_welcome.html", _welcome_context(request))
        return render(
            request,
            "accounts/dashboard_no_character.html",
            {
                "club": club,
                "membership": membership,
                "characters": characters,
                "is_admin": is_club_admin(request.user, club),
            },
        )

    character = _prepare_character(request, club, character)
    ctx = _get_dashboard_context(request, club, character, membership)
    return render(request, "accounts/dashboard.html", ctx)


# =============================================================================
# HTMX Partial Endpoints
# =============================================================================


@club_member_required
def dashboard_partial(request, club_slug, provider_key):
    """HTMX partial endpoint for a dashboard provider."""
    club = request.club
    membership = request.membership
    character = selected_character(request)

    if character is None:
        raise Http404("No character selected.")
    character = _prepare_character(request, club, character)

    provider = get_provider(provider_key)
    if provider is None:
        raise Http404(f"Provider '{provider_key}' not found.")

    if not provider_enabled(provider, club):
        raise Http404(f"Provider '{provider_key}' not available.")

    if not provider.should_show(request, club, character, membership):
        raise Http404(f"Provider '{provider_key}' not available.")

    ctx = provider.get_context(request, club, character, membership)
    html = render_to_string(provider.template, {"provider_context": ctx}, request=request)
    return HttpResponse(html)


# =============================================================================
# Character Preview Endpoint
# =============================================================================


@club_member_required
def character_preview(request, club_slug, pk):
    """Character preview endpoint returning JSON for tooltip."""
    membership = request.membership
    character = get_object_or_404(prefetch_classes(club_queryset(request, Character)), pk=pk)

    # Verify ownership
    if character.owner_id != membership.id:
        raise Http404("Not your character.")

    # Build preview data using shared helper
    stats = build_header_stats(character, club=request.club)

    return JsonResponse(
        {
            "name": character.name,
            "level": character.level,
            "char_class": character.class_summary,
            "species": character.species,
            "coins_available": stats["coin_summary"].available,
            "junk_count": stats["junk_count"],
            "junk_value": stats["junk_value"],
            "downtime_balance": stats["downtime_balance"],
        }
    )


@club_member_required
def print_session_pack_modal(request, club_slug, pk):
    """HTMX partial endpoint for the Print session pack options modal."""
    character = club_get_object_or_404(request, Character, pk=pk)

    # Verify ownership
    if character.owner_id != request.membership.id:
        raise Http404("Not your character.")

    # Compute ledger diff since last print
    diff = _compute_print_diff(character)

    return render(
        request,
        "accounts/_print_session_pack_modal.html",
        {
            "club": request.club,
            "character": character,
            "diff": diff,
        },
    )


def _compute_print_diff(character):
    """Compute grouped summary of ledger changes since last_printed_at.

    Uses ``created`` (DateTimeField, auto_now_add) rather than ``date``
    (DateField) so entries created on the same day as the print do not
    reappear after printing. Backdated entries added after a print still
    show because their ``created`` timestamp is later than ``last_printed_at``.

    Returns a dict with keys:
    - 'first_print': bool (True if never printed before)
    - 'coins': int (net coin change in cp)
    - 'items': list of (item_name, net_qty) where net_qty != 0
    - 'quests': list of quest names completed
    - 'downtime': list of dict with 'action', 'coins', 'items' (list of (item_name, qty))
    """
    last_printed = character.last_printed_at
    if last_printed is None:
        entries = LedgerEntry.objects.filter(character=character).order_by("date", "id")
        first_print = True
    else:
        entries = LedgerEntry.objects.filter(
            character=character, created__gt=last_printed
        ).order_by("date", "id")
        first_print = False

    if not entries:
        return {
            "first_print": first_print,
            "coins": 0,
            "items": [],
            "quests": [],
            "downtime": [],
        }

    coins_net = 0
    items_net = defaultdict(int)
    quests_completed = set()
    downtime_rewards = []

    for entry in entries:
        lines = entry.lines.select_related("item")
        if entry.kind in (LedgerEntry.Kind.QUEST_TURN_IN, LedgerEntry.Kind.QUEST_REWARD):
            # Quest entries: extract quest name from note
            # Note format: "Turned in for quest {name}" or "Reward for quest {name}"
            if entry.note:
                if "quest " in entry.note.lower():
                    # Extract quest name after "quest "
                    parts = entry.note.split("quest ", 1)
                    if len(parts) > 1:
                        quest_name = parts[1].strip()
                        quests_completed.add(quest_name)
            # Skip coins/items from quest entries to avoid double-counting
            continue
        elif (
            entry.kind == LedgerEntry.Kind.AWARD
            and entry.note
            and entry.note.startswith("Downtime: ")
        ):
            # Downtime award: record separately
            action_name = entry.note[len("Downtime: ") :].strip()
            downtime_coins = 0
            downtime_items = []
            for line in lines:
                if line.coins:
                    downtime_coins += line.coins
                if line.item_id and line.quantity:
                    downtime_items.append((line.item.name, line.quantity))
            downtime_rewards.append(
                {
                    "action": action_name,
                    "coins": downtime_coins,
                    "items": downtime_items,
                }
            )
            # Skip coins/items from downtime entries to avoid double-counting
            continue
        # All other entries: aggregate coins and items
        for line in lines:
            if line.coins:
                coins_net += line.coins
            if line.item_id and line.quantity:
                items_net[line.item.name] += line.quantity

    # Filter out zero-net items
    items_list = [(name, qty) for name, qty in items_net.items() if qty != 0]
    items_list.sort(key=lambda x: x[0])

    return {
        "first_print": first_print,
        "coins": coins_net,
        "items": items_list,
        "quests": sorted(quests_completed),
        "downtime": downtime_rewards,
    }

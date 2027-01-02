from django.http import Http404, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, render
from django.utils import timezone

from accounts.htmx import is_htmx
from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404, club_queryset
from character_build.attacks import attack_rows
from character_options.editions import club_edition
from map.hexgrid import DEFAULT_RADIUS
from map.models import HexMap
from map.render import build_cells
from map.visibility import location_reveal, visible_positions
from play_sessions.core import club_today
from play_tracker import printing
from play_tracker.tracker import tracker_for
from quests.services import completions_left, missing_items, needed_by_open_quests

from ..access import require_inventory_access
from ..classes import prefetch_classes
from ..inventory import coin_summary, inventory_rows
from ..item_cards import CARD_CAP, CARDS_PER_SHEET, build_cards, chunk, too_many
from ..models import Character

LAYOUTS = ("full", "grid")
COPIES = ("type", "item")

# Session pack options and their defaults for a plain GET link.
PACK_OPTIONS = {"sheet": "1", "items": "1", "quests": "1", "map": "0"}


def pack_options(request):
    """Read the session pack options.

    A POST from the options form carries a "pack" marker. Its checkboxes are
    absent when unchecked, so a missing option means off. Any other request
    reads the query string and falls back to the defaults.
    """
    if request.method == "POST" and "pack" in request.POST:
        return {key: request.POST.get(key) == "1" for key in PACK_OPTIONS}
    return {key: request.GET.get(key, default) == "1" for key, default in PACK_OPTIONS.items()}


def character_maps(request, character):
    """The club's active maps, each as this character's players' view."""
    maps = []
    for hex_map in HexMap.objects.for_club(request.club).filter(archived=False):
        visible = visible_positions(hex_map, [character])
        reveal = location_reveal(hex_map, {"visible": visible, "picked": [character]})
        cells = build_cells(
            hex_map, 0, 0, DEFAULT_RADIUS, visible, club_slug=request.club.slug, reveal=reveal
        )
        maps.append({"hex_map": hex_map, **cells})
    return maps


def _card_kwargs(character):
    """Return the edition and attack rows that make a character's cards show their numbers."""
    return {
        "edition": character.rules_edition or club_edition(character.club),
        "attacks": {row.item_id: row for row in attack_rows(character)},
    }


@club_member_required
def print_items(request, club_slug, pk):
    character = club_get_object_or_404(request, Character, pk=pk)
    require_inventory_access(request.user, character)

    # Handle POST: update last_printed_at when user clicks Print
    if request.method == "POST":
        character.last_printed_at = timezone.now()
        character.save(update_fields=["last_printed_at"])

    copies = request.GET.get("copies", "type")
    if copies not in COPIES:
        return HttpResponseBadRequest("Unknown copies.")
    inv_rows = inventory_rows(character)
    pairs = [(r.item, r.owned) for r in inv_rows]
    is_stacked = any(r.item.is_stacked for r in inv_rows)
    over = too_many(pairs, copies)
    sheets = [] if over else chunk(build_cards(pairs, copies, **_card_kwargs(character)))
    return render(
        request,
        "player_characters/characters/print.html",
        {
            "character": character,
            "owner": character.name,
            "sheets": sheets,
            "copies": copies,
            "too_many": over,
            "card_cap": CARD_CAP,
            "coins": coin_summary(character),
            "printed_on": club_today(request.club),
            "layout": "",
            "is_stacked": is_stacked,
        },
    )


@club_member_required
def print_item(request, club_slug, pk, item_pk):
    character = club_get_object_or_404(request, Character, pk=pk)
    require_inventory_access(request.user, character)
    row = next(
        (r for r in inventory_rows(character) if r.item.pk == item_pk),
        None,
    )
    if row is None:
        raise Http404
    layout = request.GET.get("layout")
    context = {
        "character": character,
        "owner": character.name,
        "row": row,
        "printed_on": club_today(request.club),
        "card_cap": CARD_CAP,
    }
    if layout is None:
        return render(
            request,
            "player_characters/characters/print_item_choose.html",
            context,
        )
    if layout not in LAYOUTS:
        return HttpResponseBadRequest("Unknown layout.")
    copies = request.GET.get("copies", "type")
    if copies not in COPIES:
        return HttpResponseBadRequest("Unknown copies.")
    # A stacked item prints one card with its total units held; "copies=item"
    # would not multiply it, so treat it as type without a 400.
    if row.item.is_stacked:
        copies = "type"
    pairs = [(row.item, row.owned)]
    over = too_many(pairs, copies)
    cards = [] if over else build_cards(pairs, copies, **_card_kwargs(character))
    if layout == "full":
        sheets = []
    else:
        sheets = chunk(cards)
        pad = (-len(cards)) % CARDS_PER_SHEET
        context["empty_cells"] = range(pad)
    context.update(layout=layout, copies=copies, too_many=over, cards=cards, sheets=sheets)
    return render(request, "player_characters/characters/print_item.html", context)


@club_member_required
def print_session_pack(request, club_slug, pk):
    """Combined print view for session pack: table sheet, item cards,
    quests, map."""
    character = get_object_or_404(prefetch_classes(club_queryset(request, Character)), pk=pk)
    require_inventory_access(request.user, character)

    # Handle POST: update last_printed_at when user clicks Print
    if request.method == "POST":
        printing.mark_printed(character)

    from accounts.features import feature_enabled

    options = pack_options(request)
    include_sheet = options["sheet"]
    include_items = options["items"]
    include_quests = options["quests"] and feature_enabled(request.club, "quests")
    include_map = options["map"] and feature_enabled(request.club, "map")

    today = club_today(request.club)
    sheet = (
        printing.sheet_context(tracker_for(character), today, character=character)
        if include_sheet
        else None
    )
    coins = coin_summary(character)
    inv_rows = inventory_rows(character)

    # Item cards data
    pairs = [(r.item, r.owned) for r in inv_rows]
    over = too_many(pairs, "type")
    item_sheets = [] if over else chunk(build_cards(pairs, "type", **_card_kwargs(character)))

    # Ready quests data (using quests.services)
    ready_quests = []
    if include_quests and feature_enabled(character.club, "quests"):
        open_quests_by_item = needed_by_open_quests(character, today)
        # Deduplicate quests since a quest with multiple requirements appears under each item
        seen = set()
        for quests in open_quests_by_item.values():
            for q in quests:
                if q.pk in seen:
                    continue
                seen.add(q.pk)
                if not missing_items(q, character):
                    # How many completions the club still has left, mirroring the
                    # quest board (quests/views/play.py index). The notice partial
                    # reads quest.left to render the "N left" line.
                    q.left = completions_left(q)
                    # Tilt is deliberately not set here: this is a print page, and a
                    # non-empty tilt rotates notices on paper. An unset tilt renders
                    # the harmless wm-notice--tilt- class with no rotation.
                    ready_quests.append(q)

    maps = character_maps(request, character) if include_map else []

    # Check if request is from htmx (modal flow)
    from_htmx = is_htmx(request)

    return render(
        request,
        "player_characters/characters/print_session_pack.html",
        {
            "character": character,
            "owner": character.name,
            "include_sheet": include_sheet,
            "sheet": sheet,
            "include_items": include_items,
            "include_quests": include_quests,
            "include_map": include_map,
            "coins": coins,
            "inv_rows": inv_rows,
            "item_sheets": item_sheets,
            "too_many": over,
            "card_cap": CARD_CAP,
            "ready_quests": ready_quests,
            "maps": maps,
            "printed_on": today,
            "from_htmx": from_htmx,
        },
    )

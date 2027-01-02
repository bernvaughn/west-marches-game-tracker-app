from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils import timezone

from accounts.htmx import hx_response
from accounts.permissions import admin_or_gm_required, club_member_required
from accounts.request_flow import (
    create_approve_decline_views,
    queue_queryset,
)
from accounts.scoping import club_get_object_or_404, club_queryset
from core.numbers import int_or
from player_characters import life
from player_characters.selection import selected_character
from player_items.notices import join_names, notify_decision

from ..forms_requests import CreditRequestForm, VisitRequestForm
from ..models import HexMap, Location, LocationCredit, MapRequest, Tile
from ..services import apply_credit
from ..visibility import (
    found_location_ids,
    is_map_editor,
    location_reveal,
    own_characters,
    resolve_view,
    visible_positions,
)
from .core import tile_title

LOCATION_KINDS = {
    LocationCredit.Kind.DISCOVERED,
    LocationCredit.Kind.EXPLORED,
    MapRequest.Kind.FOUND,
}


def _get_map(request, map_id, is_editor):
    hex_map = club_get_object_or_404(request, HexMap, pk=map_id)
    if hex_map.archived and not is_editor:
        raise Http404
    return hex_map


def _get_visible_location(request, pk, is_editor):
    location = club_get_object_or_404(request, Location, pk=pk)
    hex_map = location.tile.map
    if hex_map.archived and not is_editor:
        raise Http404
    if not is_editor:
        visible = visible_positions(hex_map, own_characters(request))
        if (location.tile.q, location.tile.r) not in visible:
            raise Http404
    discovered = LocationCredit.objects.filter(
        location=location, kind=LocationCredit.Kind.DISCOVERED, characters__isnull=False
    )
    if not location.revealed_to_club and not discovered.exists():
        raise Http404
    return location


def _need_membership(request):
    if request.membership is None:
        raise PermissionDenied


def _location_label(location, characters, is_editor, secret=False):
    """Name for a request. Players see it only when every picked character found it."""
    if location is None:
        return "Location deleted"
    if is_editor:
        return location.name
    if secret or not characters:
        return "Unknown location"
    if all(location.pk in found_location_ids([c]) for c in characters):
        return location.name
    return "Unknown location"


def _default_character(request):
    sel = selected_character(request)
    return {"characters": [sel.pk]} if sel else {}


def _blocked_picks(characters):
    """Return the act_block_reason strings of picked characters that cannot act."""
    reasons = []
    for character in characters:
        reason = life.act_block_reason(character)
        if reason:
            reasons.append(reason)
    return reasons


def _annotate_tile(req):
    """Annotate req with tile_q and tile_r from tile or location."""
    src = req.tile or (req.location.tile if req.location else None)
    req.tile_q = req.q if req.q is not None else (src.q if src else None)
    req.tile_r = req.r if req.q is not None else (src.r if src else None)


def _visit_place(request, hex_map, q, r):
    """Title and subtitle for a visit form. Names only what this viewer may know."""
    if q is None or r is None:
        return "Request a visit", hex_map.name
    subtitle = f"{hex_map.name}, tile ({q}, {r})"
    view = resolve_view(request, hex_map)
    if view["visible"] is not None and (q, r) not in view["visible"]:
        return f"Request a visit: {tile_title(None, [], [])}", subtitle
    tile = (
        Tile.objects.for_club(request.club)
        .filter(map=hex_map, q=q, r=r)
        .prefetch_related("locations")
        .first()
    )
    locations = sorted(tile.locations.all(), key=lambda loc: loc.pk) if tile else []
    placeholders = []
    reveal = location_reveal(hex_map, view)
    if reveal is not None:
        placeholders = [loc for loc in locations if loc.pk in reveal["placeholders"]]
        locations = [loc for loc in locations if loc.pk in reveal["found"]]
    return f"Request a visit: {tile_title(tile, locations, placeholders)}", subtitle


@club_member_required
def visit_new(request, club_slug, map_id):
    is_editor = is_map_editor(request.user, request.club)
    hex_map = _get_map(request, map_id, is_editor)
    _need_membership(request)
    chars = own_characters(request)
    gq, gr = int_or(request.GET.get("q")), int_or(request.GET.get("r"))
    fixed_tile = gq is not None and gr is not None
    if request.method == "POST":
        form = VisitRequestForm(
            request.POST, club=request.club, characters_qs=chars, fixed_tile=fixed_tile
        )
        if form.is_valid():
            blocked = _blocked_picks(form.cleaned_data["characters"])
            if blocked:
                form.add_error("characters", blocked[0])
            else:
                d = form.cleaned_data
                tile = Tile.objects.filter(map=hex_map, q=d["q"], r=d["r"]).first()
                req = MapRequest.objects.create(
                    club=request.club,
                    kind=MapRequest.Kind.VISIT,
                    map=hex_map,
                    q=d["q"],
                    r=d["r"],
                    tile=tile,
                    date=d["date"],
                    note=d["note"],
                    requested_by=request.membership,
                )
                req.characters.set(d["characters"])
                messages.success(request, "Visit request sent.")
                return redirect("map:requests", club_slug=club_slug)
    else:
        form = VisitRequestForm(
            club=request.club,
            characters_qs=chars,
            fixed_tile=fixed_tile,
            initial={
                "q": gq if fixed_tile else 0,
                "r": gr if fixed_tile else 0,
                **_default_character(request),
            },
        )
    title, subtitle = _visit_place(request, hex_map, gq, gr)
    return render(
        request,
        "map/requests/form.html",
        {
            "club": request.club,
            "form": form,
            "title": title,
            "hex_map": hex_map,
            "subtitle": subtitle,
            "has_characters": chars.exists(),
        },
    )


@club_member_required
def credit_new(request, club_slug, location_id, kind):
    if kind not in LOCATION_KINDS:
        raise Http404
    is_editor = is_map_editor(request.user, request.club)
    location = _get_visible_location(request, location_id, is_editor)
    _need_membership(request)
    chars = own_characters(request)
    if request.method == "POST":
        form = CreditRequestForm(request.POST, club=request.club, characters_qs=chars)
        if form.is_valid():
            blocked = _blocked_picks(form.cleaned_data["characters"])
            if blocked:
                form.add_error("characters", blocked[0])
            else:
                d = form.cleaned_data
                tile = location.tile
                req = MapRequest.objects.create(
                    club=request.club,
                    kind=kind,
                    location=location,
                    tile=tile,
                    map=tile.map,
                    q=tile.q,
                    r=tile.r,
                    date=d["date"],
                    note=d["note"],
                    requested_by=request.membership,
                )
                req.characters.set(d["characters"])
                messages.success(request, "Request sent.")
                return redirect("map:requests", club_slug=club_slug)
    else:
        form = CreditRequestForm(
            club=request.club, characters_qs=chars, initial=_default_character(request)
        )
    if request.method == "POST":
        picked_ids = {int_or(v, 0) for v in request.POST.getlist("characters")}
    else:
        picked_ids = set(_default_character(request).get("characters", []))
    picked = [c for c in chars if c.pk in picked_ids]
    label = _location_label(location, picked, is_editor, secret=(kind == "found"))
    tile = location.tile
    return render(
        request,
        "map/requests/form.html",
        {
            "club": request.club,
            "form": form,
            "title": "Request a found mark" if kind == "found" else f"Request {kind} credit",
            "hex_map": location.tile.map,
            "location_label": label,
            "subtitle": f"Map: {tile.map.name}. Tile: {tile.q}, {tile.r}. Location: {label}",
            "has_characters": chars.exists(),
        },
    )


def _can_approve(req, characters):
    if not characters:
        return False
    if req.kind == MapRequest.Kind.VISIT:
        return req.map_id is not None and req.q is not None and req.r is not None
    return req.location_id is not None


@club_member_required
def queue(request, club_slug):
    is_editor = is_map_editor(request.user, request.club)
    qs = club_queryset(request, MapRequest)
    if not is_editor:
        qs = qs.filter(requested_by=request.membership) if request.membership else qs.none()
    qs = qs.select_related(
        "map", "location__tile", "tile", "requested_by__user", "decided_by__user"
    ).prefetch_related("characters")
    qs = queue_queryset(qs, MapRequest.Status.REQUESTED)
    requests_list = list(qs)
    for req in requests_list:
        picked = list(req.characters.all())
        req.location_label = _location_label(req.location, picked, is_editor)
        _annotate_tile(req)
        req.can_approve = _can_approve(req, list(req.characters.all()))
    return render(
        request,
        "map/requests/queue.html",
        {"club": request.club, "is_editor": is_editor, "requests": requests_list},
    )


def _get_object(request, pk):
    return club_get_object_or_404(request, MapRequest, pk=pk)


def _on_approve(req, chars, request):
    apply_credit(
        req.kind,
        chars,
        req.date,
        location=req.location,
        hex_map=req.map,
        q=req.q,
        r=req.r,
        created_by=request.membership,
        source_message=None,
    )


def _notice_text(req, chars, status, decision_note):
    char_names = [c.name for c in chars]
    kind_label = {
        MapRequest.Kind.VISIT: "visit",
        MapRequest.Kind.DISCOVERED: "discovered credit",
        MapRequest.Kind.EXPLORED: "explored credit",
        MapRequest.Kind.FOUND: "found mark",
    }[req.kind]
    name_str = join_names(char_names)
    return f"Your {kind_label} request for {name_str} was {status}."


FLOW = dict(
    model=MapRequest,
    open_status=MapRequest.Status.REQUESTED,
    approved_status=MapRequest.Status.APPROVED,
    declined_status=MapRequest.Status.DECLINED,
    get_object=_get_object,
    can_approve=_can_approve,
    cannot_approve_message="This request cannot be approved. Decline it instead.",
    on_approve=_on_approve,
    notice_text=_notice_text,
)

approve, decline = create_approve_decline_views(**FLOW, redirect_name="map:requests")


# Bulk kinds that can be approved together in one modal. VISIT requests keep
# their individual approve button and are excluded from the bulk action.
BULK_KINDS = (
    MapRequest.Kind.DISCOVERED,
    MapRequest.Kind.EXPLORED,
    MapRequest.Kind.FOUND,
)


@admin_or_gm_required
def bulk_approve(request, club_slug):
    """GET: render the bulk-approve modal grouped by credit kind.
    POST: approve every selected REQUESTED request in one transaction.
    """
    ids = (
        request.GET.getlist("requests")
        if request.method == "GET"
        else request.POST.getlist("requests")
    )
    qs = (
        club_queryset(request, MapRequest)
        .filter(pk__in=ids, status=MapRequest.Status.REQUESTED, kind__in=BULK_KINDS)
        .select_related("map", "location__tile", "tile", "requested_by__user")
        .prefetch_related("characters")
        .order_by("kind", "created")
    )
    requests_list = []
    for req in qs:
        picked = list(req.characters.all())
        req.location_label = _location_label(req.location, picked, True)
        _annotate_tile(req)
        requests_list.append(req)
    groups = {}
    for req in requests_list:
        groups.setdefault(req.kind, []).append(req)

    if request.method == "POST":
        approved = 0
        with transaction.atomic():
            for req in requests_list:
                if not req.location:
                    continue
                chars = list(req.characters.all())
                claimed = MapRequest.objects.filter(
                    pk=req.pk, status=MapRequest.Status.REQUESTED
                ).update(
                    status=MapRequest.Status.APPROVED,
                    decided_by=request.membership,
                    decided_at=timezone.now(),
                )
                if not claimed:
                    continue
                apply_credit(
                    req.kind,
                    chars,
                    req.date,
                    location=req.location,
                    hex_map=req.map,
                    q=req.q,
                    r=req.r,
                    created_by=request.membership,
                    source_message=None,
                )
                text = _notice_text(req, chars, "approved", "")
                character = chars[0] if len(chars) == 1 else None
                notify_decision(req.requested_by, character, text)
                approved += 1
        message = f"Approved {approved} request(s)."
        skipped = len(ids) - approved
        if skipped:
            message += (
                f" {skipped} request(s) were skipped "
                "(already decided, visits, or missing a location)."
            )
        messages.success(request, message, extra_tags="toast-success")
        return hx_response(trigger={"appModalClose": True}, refresh=True)

    return render(
        request,
        "map/requests/bulk_approve_modal.html",
        {
            "club": request.club,
            "groups": groups,
            "request_ids": ids,
        },
    )

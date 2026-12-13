"""Views for reviewing and deciding bundle proposals.

Everything is club-admin only. Children are decided on the bundle page, never
on the generic change page.
"""

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.features import FEATURES_BY_KEY, feature_enabled
from accounts.permissions import club_admin_required
from accounts.scoping import club_get_object_or_404

from ..change_kinds import ChangeInvalid, ChangeNotApplicable, ChangeNotUndoable
from ..change_kinds import get as get_kind
from ..change_kinds.bundle import _child_name, approve_child, ordered_children, waiting_names
from ..models import ProposedChange
from ..previews import preview_for
from ..services.changes import approve, reject, undo
from ..similar_names import find_similar_item_names


def _child_cards(parent, club):
    """Build the card context for each child of the bundle."""
    club_slug = parent.club.slug
    children = ordered_children(parent)
    approved_temp_ids = {
        child.temp_id for child in children if child.status == ProposedChange.Status.APPROVED
    }
    cards = []
    for child in children:
        try:
            kind = get_kind(child.kind)
            kind_label = kind.label
        except ChangeInvalid:
            kind_label = child.kind
            kind = None
        # _child_name also renders stock children and renames (old -> new)
        name = _child_name(child)
        preview = preview_for(child)
        waiting = None
        if child.status == ProposedChange.Status.PENDING:
            waiting = waiting_names(child, parent, approved_temp_ids)

        # Similar item names warning for pending item_create children
        similar = []
        similar_warning = ""
        if child.status == ProposedChange.Status.PENDING and child.kind == "item_create":
            child_name = (child.effective_payload or {}).get("name", "")
            if child_name:
                # Exclude all children of this bundle
                exclude_ids = [c.pk for c in children]
                matches = find_similar_item_names(
                    parent.club, child_name, exclude_change_ids=exclude_ids
                )
                similar = matches
                if matches:
                    parts = []
                    for m in matches:
                        if m["item_id"] is not None:
                            parts.append(f'"{m["name"]}" (item #{m["item_id"]})')
                        else:
                            parts.append(f'"{m["name"]}" (proposal #{m["proposed_change_id"]})')
                    similar_warning = ", ".join(parts)

        created_url = None
        if child.target_id:
            if child.kind in ("item_create", "item_update", "item_retire"):
                created_url = reverse("items:detail", args=[club_slug, child.target_id])
            elif child.kind == "downtime_action_create":
                created_url = reverse("downtime:action_edit", args=[club_slug, child.target_id])
            elif child.kind in ("shop_create", "shop_stock_update"):
                created_url = reverse("shops:detail", args=[club_slug, child.target_id])
            elif child.kind == "quest_create":
                created_url = reverse("quests:edit", args=[club_slug, child.target_id])
            elif child.kind == "rotation_create":
                created_url = reverse("shops:rotation_edit", args=[club_slug, child.target_id])
            elif child.kind in ("starting_class_entry", "starting_class_entry_remove"):
                created_url = reverse(
                    "starting_equipment:class_entry_edit", args=[club_slug, child.target_id]
                )
            elif child.kind in ("starting_background_entry", "starting_background_entry_remove"):
                created_url = reverse(
                    "starting_equipment:background_entry_edit", args=[club_slug, child.target_id]
                )
            elif child.kind in ("starting_level_grant", "starting_level_remove"):
                created_url = reverse(
                    "starting_equipment:level_grant_edit", args=[club_slug, child.target_id]
                )
            elif child.kind in ("starting_magic_entitlement", "starting_magic_remove"):
                created_url = reverse(
                    "starting_equipment:magic_entitlement_edit", args=[club_slug, child.target_id]
                )
        # Feature off: computed from the club (no per-child query).
        off_label = None
        if kind is not None:
            feature = getattr(kind, "feature", None)
            if feature is not None and not feature_enabled(club, feature):
                off_label = FEATURES_BY_KEY[feature].label
        # Mark children whose admin edits were replaced by the agent
        replaced = bool(child.replaced_edits)
        cards.append(
            {
                "child": child,
                "kind_label": kind_label,
                "name": name,
                "status": child.status,
                "status_display": child.get_status_display(),
                "preview": preview,
                "waiting": waiting,
                "similar": similar,
                "similar_warning": similar_warning,
                "created_url": created_url,
                "replaced_edits": replaced,
                "feature_off": off_label is not None,
                "feature_off_label": off_label,
            }
        )
    return cards


@club_admin_required
def bundle_detail(request, club_slug, pk):
    parent = club_get_object_or_404(request, ProposedChange, pk=pk)
    if parent.kind != "bundle":
        return redirect("agent_access:change_detail", club_slug=club_slug, pk=parent.pk)
    cards = _child_cards(parent, request.club)
    return render(
        request,
        "agent_access/bundles/detail.html",
        {
            "parent": parent,
            "cards": cards,
            "has_pending": parent.children.filter(status=ProposedChange.Status.PENDING).exists(),
        },
    )


@club_admin_required
@require_POST
def bundle_approve(request, club_slug, pk):
    parent = club_get_object_or_404(request, ProposedChange, pk=pk)
    try:
        approve(parent, request.user)
        messages.success(request, "Bundle approved.")
    except ChangeNotApplicable:
        parent.refresh_from_db()
        messages.info(request, f"This bundle is already {parent.status}.")
    except (ChangeInvalid, ChangeNotUndoable, NotImplementedError) as exc:
        messages.error(request, str(exc))
    return redirect("agent_access:bundle_detail", club_slug=club_slug, pk=pk)


@club_admin_required
@require_POST
def bundle_child_approve(request, club_slug, pk, child_pk):
    parent = club_get_object_or_404(request, ProposedChange, pk=pk)
    child = get_object_or_404(
        ProposedChange.objects.for_club(parent.club), pk=child_pk, parent=parent
    )
    try:
        approve_child(child, request.user)
        kind_label = get_kind(child.kind).label
        name = _child_name(child)
        messages.success(request, f"{kind_label} approved: {name}.")
    except ChangeNotApplicable as exc:
        messages.info(request, str(exc))
    except (ChangeInvalid, ChangeNotUndoable, NotImplementedError) as exc:
        messages.error(request, str(exc))
    return redirect("agent_access:bundle_detail", club_slug=club_slug, pk=pk)


@club_admin_required
@require_POST
def bundle_reject(request, club_slug, pk):
    parent = club_get_object_or_404(request, ProposedChange, pk=pk)
    try:
        reject(parent, request.user, reason=request.POST.get("reason", ""))
        messages.success(request, "Bundle rejected.")
    except ChangeNotApplicable:
        parent.refresh_from_db()
        messages.info(request, f"This bundle is already {parent.status}.")
    except (ChangeInvalid, ChangeNotUndoable, NotImplementedError) as exc:
        messages.error(request, str(exc))
    return redirect("agent_access:bundle_detail", club_slug=club_slug, pk=pk)


@club_admin_required
@require_POST
def bundle_undo(request, club_slug, pk):
    parent = club_get_object_or_404(request, ProposedChange, pk=pk)
    try:
        undo(parent, request.user)
        messages.success(request, "Bundle undone.")
    except ChangeNotApplicable:
        parent.refresh_from_db()
        messages.info(request, f"This bundle is already {parent.status}.")
    except ChangeNotUndoable as exc:
        messages.error(request, str(exc))
    except (ChangeInvalid, NotImplementedError) as exc:
        messages.error(request, str(exc))
    return redirect("agent_access:bundle_detail", club_slug=club_slug, pk=pk)

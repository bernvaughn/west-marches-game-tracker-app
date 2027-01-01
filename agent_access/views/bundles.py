"""Views for reviewing and deciding bundle proposals.

Everything is club-admin only. Children are decided on the bundle page, never
on the generic change page.
"""

from contextlib import suppress
from copy import copy, deepcopy

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.features import FEATURES_BY_KEY, feature_enabled
from accounts.permissions import club_admin_required
from accounts.scoping import club_get_object_or_404
from items.models import Item

from ..change_kinds import (
    ChangeInvalid,
    ChangeNotApplicable,
    ChangeNotUndoable,
    ChangeStale,
    lookups,
)
from ..change_kinds import get as get_kind
from ..change_kinds.bundle import (
    STARTING_TABLES,
    _child_name,
    _walk_refs,
    approve_child,
    ordered_children,
    waiting_names,
)
from ..models import ProposedChange
from ..previews import kind_warnings, preview_for
from ..services.changes import approve, reject, undo
from ..services.plan_room import PlanLimitRefused, flash_limit
from ..similar_names import find_similar_item_names
from .revision import posted_revision

UPDATE_KINDS = {
    "character_option_update",
    "subclass_update",
    "feat_update",
    "option_feature_update",
    "spell_update",
    "goal_update",
}
STALE_MESSAGE = (
    "This bundle changed after you opened it. Check the new content, then approve again."
)


def _starting_preview(child, item_ids):
    """Show real approved items and temporary IDs for outstanding dependencies."""
    payload = deepcopy(child.effective_payload or {})

    def resolve_item(item, ref_key, value, target_key, _family):
        if value in item_ids and item_ids[value]:
            item[target_key] = item_ids[value]
            del item[ref_key]

    _walk_refs(payload, child.kind, resolve_item)
    probe = copy(child)
    probe.edited_payload = payload
    preview = preview_for(probe)
    bag_ref = payload.get("item_ref") if child.kind == "starting_level_grant" else None
    if bag_ref and preview:
        preview[1]["after_blocks"][0]["lines"].append(
            {"item": Item(name=bag_ref), "quantity": 1, "choice_group": "", "is_choice": False}
        )
    return preview


def _diff_rows(child, children):
    """Changed before and after rows from the kind's diff, or [] when they cannot be built."""
    try:
        probe = child
        payload = child.effective_payload or {}
        ref = payload.get("source_ref")
        if ref:
            sibling = next((c for c in children if c.temp_id == ref), None)
            probe = copy(child)
            probe.edited_payload = {
                **deepcopy(payload),
                "source_name": _child_name(sibling) if sibling else ref,
            }
        return [row for row in get_kind(child.kind).diff(probe) if row.before != row.after]
    except Exception:
        return []


def _walk(value):
    """Yield every dict inside a payload or a ``before`` snapshot."""
    if isinstance(value, dict):
        yield value
        for inner in value.values():
            yield from _walk(inner)
    elif isinstance(value, list):
        for inner in value:
            yield from _walk(inner)


def _want(wanted, model, pk, club=None):
    wanted.setdefault((model, club), set()).add(pk)


def _preload(parent, children):
    """Load the rows the cards read, one ``in_bulk`` query for each model.

    Returns ``{child.pk: row or None}`` for each update target that was looked up, so the page
    can tell that a target was deleted.
    """
    from character_options import models as opt
    from character_options.kinds import KINDS
    from goals.models import ClubGoal
    from shops.models import Shop
    from spells.models import Spell

    from ..change_kinds.goal import _model as reward_model
    from ..change_kinds.goal import reward_key
    from ..change_kinds.option_feature import SOURCE_TYPES
    from ..change_kinds.option_feature import _model as source_model

    club = parent.club
    wanted = {}
    targets = []
    for child in children:
        payload = child.effective_payload or {}
        for data in (*_walk(payload), *_walk(child.before)):
            for key in ("class_id", "spell_list_class_id"):
                _want(wanted, opt.CharacterClass, data.get(key), club)
            for pk in data.get("classes") or ():
                _want(wanted, opt.CharacterClass, pk)
            if data.get("source_type") in SOURCE_TYPES:
                _want(wanted, source_model(data["source_type"]), data.get("source_id"))
            _want(wanted, Spell, data.get("spell_id"), club)
            _want(wanted, Item, data.get("item_id"))
            _want(wanted, Shop, data.get("shop_id"))
            for key in data.get("planned") or ():
                if isinstance(key, str) and ":" in key:
                    kind, _, pk = key.partition(":")
                    with suppress(KeyError, ValueError):
                        _want(wanted, reward_model(kind), int(pk))
            for entry in data.get("planned_rewards") or ():
                with suppress(KeyError, TypeError, ValueError):
                    kind, _, pk = reward_key(entry).partition(":")
                    _want(wanted, reward_model(kind), int(pk))
        target = None
        if child.kind == "character_option_update" and payload.get("option_type") in KINDS:
            target = (KINDS[payload["option_type"]].model, payload.get("option_id"))
        elif child.kind == "subclass_update":
            target = (opt.Subclass, payload.get("subclass_id"))
        elif child.kind == "feat_update":
            target = (opt.Feat, payload.get("feat_id"))
        elif child.kind == "option_feature_update":
            target = (opt.OptionFeature, payload.get("feature_id"))
        elif child.kind == "spell_update":
            target = (Spell, payload.get("spell_id"))
        elif child.kind == "goal_update":
            target = (ClubGoal, payload.get("goal_id"))
        if target is not None:
            targets.append((child.pk, *target))
            _want(wanted, target[0], target[1], club if target[0] is not ClubGoal else None)
    for (model, scope), pks in wanted.items():
        lookups.load(model, pks, scope)
    found = {}
    for child_pk, model, pk in targets:
        row = lookups.find(model, pk, None if model is ClubGoal else club)
        if row is not lookups.NOT_LOADED:
            found[child_pk] = row
    return found


def _child_cards(parent, club):
    """Build the card context for each child of the bundle."""
    with lookups.page_build():
        return _build_cards(parent, club)


def _build_cards(parent, club):
    club_slug = parent.club.slug
    children = ordered_children(parent)
    for child in children:
        child.parent = parent
        child.club = parent.club
    targets = _preload(parent, children)
    approved_temp_ids = {
        child.temp_id for child in children if child.status == ProposedChange.Status.APPROVED
    }
    item_ids = {
        child.temp_id: child.target_id
        for child in children
        if child.kind == "item_create" and child.temp_id in approved_temp_ids
    }
    subclass_ids = {c.temp_id for c in children if c.kind == "subclass_create" and c.temp_id}
    grouped = {}
    for child in children:
        ref = (child.effective_payload or {}).get("source_ref")
        if child.kind == "option_feature_create" and ref in subclass_ids:
            grouped[child.pk] = ref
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
        if child.kind in STARTING_TABLES:
            preview = _starting_preview(child, item_ids)
        else:
            preview = preview_for(child)
        waiting = None
        if child.status == ProposedChange.Status.PENDING:
            waiting = waiting_names(child, parent, approved_temp_ids, children)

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
        template_id = (child.effective_payload or {}).get("template_id")
        if child.kind in STARTING_TABLES and template_id:
            created_url = reverse(
                "starting_equipment:template_detail", args=[club_slug, template_id]
            )
        elif child.target_id:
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
                "starting_template": child.kind in STARTING_TABLES,
                "replaced_edits": replaced,
                "feature_off": off_label is not None,
                "feature_off_label": off_label,
                "warnings": kind_warnings(kind, child),
                "grouped": child.pk in grouped,
                "target_row": targets.get(child.pk),
                "target_loaded": child.pk in targets,
                "target_missing": (
                    child.status == ProposedChange.Status.PENDING
                    and child.kind in UPDATE_KINDS
                    and child.pk in targets
                    and targets[child.pk] is None
                ),
            }
        )
    for card in cards:
        if card["child"].kind != "subclass_create":
            continue
        members = [
            (c["child"].effective_payload, c)
            for c in cards
            if c["grouped"] and grouped[c["child"].pk] == card["child"].temp_id
        ]
        card["preview"] = preview_for(card["child"], feature_children=members)
    for card in cards:
        card["rows"] = []
        if not card["preview"] and not card["grouped"]:
            card["rows"] = _diff_rows(card["child"], children)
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
        approve(parent, request.user, expected_revision=posted_revision(request))
        messages.success(request, "Bundle approved.")
    except ChangeStale:
        messages.error(request, STALE_MESSAGE)
    except ChangeNotApplicable:
        parent.refresh_from_db()
        messages.info(request, f"This bundle is already {parent.status}.")
    except PlanLimitRefused as exc:
        flash_limit(request, exc.message)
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
        approve_child(
            child,
            request.user,
            expected_revision=posted_revision(request),
            expected_parent_revision=posted_revision(request, "bundle_revision"),
        )
        kind_label = get_kind(child.kind).label
        name = _child_name(child)
        messages.success(request, f"{kind_label} approved: {name}.")
    except ChangeStale:
        messages.error(request, STALE_MESSAGE)
    except ChangeNotApplicable as exc:
        messages.info(request, str(exc))
    except PlanLimitRefused as exc:
        flash_limit(request, exc.message)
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
        notes = [
            note
            for note in ((child.applied or {}).get("undo_note") for child in parent.children.all())
            if note
        ]
        messages.success(request, " ".join(["Bundle undone.", *notes]))
    except ChangeNotApplicable:
        parent.refresh_from_db()
        messages.info(request, f"This bundle is already {parent.status}.")
    except ChangeNotUndoable as exc:
        messages.error(request, str(exc))
    except (ChangeInvalid, NotImplementedError) as exc:
        messages.error(request, str(exc))
    return redirect("agent_access:bundle_detail", club_slug=club_slug, pk=pk)

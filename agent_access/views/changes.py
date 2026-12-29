"""Views for reviewing and deciding proposed changes."""

import copy
import datetime
import json
import re

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from accounts.features import FEATURES_BY_KEY, feature_enabled
from accounts.permissions import (
    REFUSAL_CLUB_ADMIN,
    club_admin_required,
    is_club_admin,
    membership_in,
)
from accounts.scoping import club_get_object_or_404, club_queryset
from items.models import Item
from items.where_used import item_usage

from ..approvals import reviewable_changes
from ..change_kinds import (
    ChangeInvalid,
    ChangeNotApplicable,
    ChangeNotUndoable,
    ChangeStale,
    can_decide,
)
from ..change_kinds import get as get_kind
from ..change_kinds.item import _weight_lb, validate_weight_lb
from ..field_help import field_help, field_label
from ..models import ProposedChange
from ..previews import display_date, kind_warnings, preview_for
from ..services.bulk import BULK_APPROVE_LIMIT, SESSION_KEY, BulkResult
from ..services.changes import approve, edit, reject, undo
from ..services.plan_room import PlanLimitRefused, flash_limit
from ..services.site_feedback import (
    AlreadySent,
    NotForwardable,
    RateLimited,
    forward_to_site_admins,
)
from ..similar_names import find_similar_item_names
from ..summary import change_summary  # noqa: F401
from .revision import posted_revision

PREVIEW_FIRST_KINDS = ("quest_create", "quest_update", "quest_retire")

FILTERS = ["pending", "approved", "rejected", "reversed"]


def _kind_label(change):
    """Return the kind's human label, or the raw key for unknown kinds."""
    try:
        return get_kind(change.kind).label
    except ChangeInvalid:
        return change.kind


def _payload_form_fields(payload, posted=None):
    """Describe each payload key as an editable form field.

    For weight_hundredth_lb, show as weight_lb in pounds with up to 2 decimals.
    When `posted` is given (error re-render), show the posted text for that field.
    All form field names use the `field_` prefix.
    """
    fields = []
    posted = posted or {}
    for key, value in (payload or {}).items():
        # Special handling for weight: stored as hundredths, shown as pounds
        if key == "weight_hundredth_lb":
            form_key = "weight_lb"
            kind = "weight"
            # Show posted value if available, else convert from hundredths
            if f"field_{form_key}" in posted:
                display_value = posted[f"field_{form_key}"]
            elif value is not None:
                display_value = _weight_lb(value)
            else:
                display_value = ""
        else:
            form_key = key
            if isinstance(value, bool):
                kind = "checkbox"
            elif isinstance(value, int):
                kind = "number"
            elif isinstance(value, (list, dict)):
                kind = "json"
            elif isinstance(value, str) and len(value) > 60:
                kind = "textarea"
            else:
                kind = "text"
            display_value = posted.get(f"field_{form_key}", "" if value is None else value)

        fields.append(
            {
                "key": form_key,
                "label": field_label(form_key),
                "help": field_help(form_key),
                "kind": kind,
                "value": display_value,
                "value_json": json.dumps(value) if kind == "json" else "",
                "input_id": f"id_field_{form_key}",
                "name": f"field_{form_key}",
            }
        )
    return fields


def _payload_from_post(request, payload):
    """Rebuild the edited dict from POST fields named ``field_<key>``.

    Returns None when no field was posted (plain approve with no edits).
    Raises ChangeInvalid on bad JSON or unparsable numbers.
    All error messages are plain and use field labels.
    """
    posted = any(key.startswith("field_") for key in request.POST)
    if not posted:
        return None
    out = {}
    errors = {}
    for key, value in (payload or {}).items():
        # Special handling for weight: form sends weight_lb, we validate and convert
        if key == "weight_hundredth_lb":
            form_key = "weight_lb"
            raw = request.POST.get(f"field_{form_key}", "").strip()
            if raw == "":
                out["weight_hundredth_lb"] = None
            else:
                try:
                    hundredths = validate_weight_lb(raw)
                    out["weight_hundredth_lb"] = hundredths
                except ChangeInvalid as exc:
                    error_dict = getattr(exc, "errors", {})
                    if error_dict:
                        raw_message = next(iter(error_dict.values()))
                    else:
                        raw_message = str(exc)
                    # Build a plain form message using the field label.
                    label = field_label(form_key)
                    if "number" in raw_message:
                        errors[label] = (
                            "Weight must be a number of pounds with at most 2 decimals, "
                            "for example 1.25."
                        )
                    elif "0 or more" in raw_message:
                        errors[label] = "Weight must be 0 or more pounds."
                    elif "2 decimal" in raw_message:
                        errors[label] = "Weight must have at most 2 decimal places."
                    elif "exceeds the maximum" in raw_message:
                        errors[label] = raw_message.replace("weight_lb", label)
                    else:
                        errors[label] = raw_message.replace("weight_lb", label)
        else:
            name = f"field_{key}"
            try:
                if isinstance(value, bool):
                    out[key] = request.POST.get(name) == "on"
                elif key == "location_id" and value is None:
                    raw = request.POST.get(name, "")
                    out[key] = int(raw) if raw else None
                elif isinstance(value, int):
                    raw = request.POST.get(name, "")
                    out[key] = int(raw) if raw != "" else value
                elif isinstance(value, (list, dict)):
                    raw = request.POST.get(name, "")
                    out[key] = json.loads(raw) if raw != "" else value
                else:
                    out[key] = request.POST.get(name, "" if value is None else value)
            except (ValueError, TypeError, json.JSONDecodeError) as exc:
                raise ChangeInvalid(f"Invalid value for {key}") from exc

    if errors:
        raise ChangeInvalid("Validation failed", errors=errors)

    return out


_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _show_date(value):
    """Turn an exact ISO date string into house text. Leave every other value alone."""
    if isinstance(value, str) and _ISO_DATE.match(value):
        return display_date(value)
    return value


def diff_versions(change):
    """Build Original / Edits / Approved diff rows for a change.

    Returns a list of dicts: label, before, original, edits, edits_changed,
    approved. The edits column is only meaningful when the change has edits;
    the approved value is the effective version (what was / will be applied).
    """
    try:
        kind = get_kind(change.kind)
    except ChangeInvalid:
        return None

    original = copy.copy(change)
    original.edited_payload = None
    base = kind.diff(original)

    edited = copy.copy(change)
    edited.edited_payload = (
        change.edited_payload if change.edited_payload is not None else change.payload
    )
    edit_after = {row.label: row.after for row in kind.diff(edited)}

    rows = []
    for row in base:
        edits_after = edit_after.get(row.label, row.after)
        rows.append(
            {
                "label": row.label,
                "before": _show_date(row.before),
                "original": _show_date(row.after),
                "edits": _show_date(edits_after) if change.edited_payload is not None else None,
                "edits_changed": change.edited_payload is not None and edits_after != row.after,
                "approved": _show_date(edits_after),
            }
        )
    return rows


def _detail_context(
    request, change, edit_errors=None, edit_values=None, posted=None, read_only=False
):
    try:
        kind = get_kind(change.kind)
        kind_label = kind.label
        rows = diff_versions(change)
        fields = _payload_form_fields(change.effective_payload, posted=posted)
        editable = change.status == ProposedChange.Status.PENDING and not change.children.exists()
    except ChangeInvalid:
        kind_label = change.kind
        rows = None
        fields = None
        editable = False
        kind = None
    if read_only:
        editable = False
        fields = None

    # Feature off: computed from the request club (no per-row query).
    off_label = None
    if kind is not None:
        feature = getattr(kind, "feature", None)
        if feature is not None and not feature_enabled(request.club, feature):
            off_label = FEATURES_BY_KEY[feature].label
    change.feature_off = off_label is not None
    change.feature_off_label = off_label

    # Build replaced edits rows for display (set-aside admin edits).
    replaced_rows = None
    show_agent_updated_notice = False
    replaced_at = None
    if change.replaced_edits:
        # Show exactly the fields the admin changed, stored at set-aside time.
        # Do not re-diff against the current payload — that would drop fields
        # the agent reverted to the admin's value, and add fields the agent
        # changed that the admin never touched.
        try:
            kind = get_kind(change.kind)
            admin_edited_fields = change.replaced_edits.get("admin_edited_fields") or []
            admin_payload = change.replaced_edits.get("payload") or {}
            current_payload = change.effective_payload or {}
            # Build key -> label mapping from the change's diff rows (already computed above).
            key_to_label = {}
            for row in rows or []:
                row_label = row["label"].lower()
                for key in admin_edited_fields:
                    # Try multiple matching strategies
                    key_normalized = key.replace("_", " ").lower()
                    key_compact = key.replace("_", "").lower()
                    label_compact = row_label.replace(" ", "")
                    if (
                        key_normalized == row_label
                        or key_compact == label_compact
                        or key.lower() == row_label
                    ):
                        key_to_label[key] = row["label"]
                        break
            replaced_rows = []
            for key in admin_edited_fields:
                label = key_to_label.get(key, key.replace("_", " ").title())
                replaced_rows.append(
                    {
                        "label": label,
                        "replaced": _show_date(admin_payload.get(key)),
                        "current": _show_date(current_payload.get(key)),
                    }
                )
            replaced_at = change.replaced_edits.get("replaced_at")
            if isinstance(replaced_at, str):
                try:
                    replaced_at = datetime.datetime.fromisoformat(replaced_at)
                except ValueError:
                    pass
        except ChangeInvalid:
            replaced_rows = None
    # Show notice while pending, no new admin edits, and set-aside edits exist.
    if (
        change.replaced_edits
        and change.status == ProposedChange.Status.PENDING
        and change.edited_payload is None
    ):
        show_agent_updated_notice = True

    # Item usage warnings for item_retire and item_update (rename)
    usage = None
    if (
        not read_only
        and change.status == ProposedChange.Status.PENDING
        and change.kind
        in (
            "item_retire",
            "item_update",
        )
    ):
        payload = change.effective_payload or {}
        # For item_update, only show if new_name differs
        if change.kind == "item_update":
            new_name = payload.get("new_name", "").strip()
            name = payload.get("name", "").strip()
            if new_name and new_name.casefold() != name.casefold():
                can_see_gm = True  # Admin always sees GM details
                item = get_item_from_payload(change.club, payload)
                if item:
                    usage = item_usage(change.club, item, can_see_gm=can_see_gm)
        else:
            # item_retire
            can_see_gm = True  # Admin always sees GM details
            item = get_item_from_payload(change.club, payload, include_retired=True)
            if item:
                usage = item_usage(change.club, item, can_see_gm=can_see_gm)

    preview = preview_for(change)

    # Similar item names warning for pending item_create / item_update changes
    similar_items = []
    similar_warning = ""
    if change.status == ProposedChange.Status.PENDING and change.kind in (
        "item_create",
        "item_update",
    ):
        payload = change.effective_payload or {}
        if change.kind == "item_create":
            sim_name = payload.get("name", "")
        else:
            sim_name = payload.get("new_name", "")
        if sim_name:
            # Exclude the change itself so an admin-edited name doesn't flag its
            # own proposal. For item_update, also exclude the item being renamed.
            # target_id is only set at approval time, so fall back to name lookup.
            exclude_item_pk = None
            if change.kind == "item_update":
                if change.target_id:
                    exclude_item_pk = change.target_id
                else:
                    current_name = (change.effective_payload or {}).get("name", "")
                    if current_name:
                        item = (
                            Item.objects.for_club(change.club)
                            .filter(name__iexact=current_name, retired=False)
                            .first()
                        )
                        exclude_item_pk = item.pk if item else None
            matches = find_similar_item_names(
                change.club,
                sim_name,
                exclude_item_pk=exclude_item_pk,
                exclude_change_ids=[change.pk],
            )
            similar_items = matches
            if matches:
                parts = []
                for m in matches:
                    if m["item_id"] is not None:
                        parts.append(f'"{m["name"]}" (item #{m["item_id"]})')
                    else:
                        parts.append(f'"{m["name"]}" (proposal #{m["proposed_change_id"]})')
                similar_warning = ", ".join(parts)

    ctx = {
        "change": change,
        "kind_label": kind_label,
        "rows": rows,
        "fields": fields,
        "editable": editable,
        "read_only": read_only,
        "edit_errors": edit_errors or {},
        "edit_values": edit_values or {},
        "preview": preview,
        "payload_json": None if rows is not None else json.dumps(change.payload, indent=2),
        "replaced_rows": replaced_rows,
        "show_agent_updated_notice": show_agent_updated_notice,
        "replaced_at": replaced_at,
        "similar_items": similar_items,
        "similar_warning": similar_warning,
        "kind_warnings": kind_warnings(kind, change),
        "preview_first": (
            change.kind in PREVIEW_FIRST_KINDS
            and editable
            and bool(preview and preview[0])
            and not change.feature_off
        ),
        "edit_open": bool(edit_errors or posted),
    }
    if usage is not None:
        ctx["usage"] = usage
    return ctx


def get_item_from_payload(club, payload, include_retired=False):
    """Get the Item from a proposal payload by name (case-insensitive)."""
    name = payload.get("name", "").strip()
    if not name:
        return None
    qs = Item.objects.for_club(club)
    if not include_retired:
        qs = qs.filter(retired=False)
    return qs.filter(name__iexact=name).first()


@login_required
def change_list(request, club_slug):
    qs = reviewable_changes(request.user, request.club)
    if qs is None:
        raise PermissionDenied(REFUSAL_CLUB_ADMIN)
    status = request.GET.get("status", "pending")
    if status not in FILTERS:
        status = "pending"
    kind_filter = request.GET.get("kind", "")
    qs = qs.select_related("connection", "connection__user").order_by("-created", "-pk")
    if status != "all":
        qs = qs.filter(status=status)
    if kind_filter:
        qs = qs.filter(kind=kind_filter)
    changes = []
    kinds = {}
    for change in qs:
        try:
            kind = get_kind(change.kind)
        except ChangeInvalid:
            kind = None
        change.kind_label = kind.label if kind is not None else change.kind
        change.summary = change_summary(change)
        # Feature off: computed from the request club (no per-row query).
        off_label = None
        if kind is not None:
            feature = getattr(kind, "feature", None)
            if feature is not None and not feature_enabled(request.club, feature):
                off_label = FEATURES_BY_KEY[feature].label
        change.feature_off = off_label is not None
        change.feature_off_label = off_label
        changes.append(change)
        kinds[change.kind] = change.kind_label
    admin = is_club_admin(request.user, request.club)
    bulk_result = BulkResult.from_session(request.session.pop(SESSION_KEY, None)) if admin else None
    return render(
        request,
        "agent_access/changes/list.html",
        {
            "changes": changes,
            "status": status,
            "filters": FILTERS,
            "kind_filter": kind_filter,
            "kinds": sorted(kinds.items()),
            "bulk_result": bulk_result,
            "can_bulk": admin,
            "bulk_limit": BULK_APPROVE_LIMIT,
        },
    )


def _decision_change(request, pk, *, allow_proposer=False):
    if is_club_admin(request.user, request.club):
        return club_get_object_or_404(request, ProposedChange, pk=pk)
    # Give non-admins the same refusal for missing and restricted ids.
    change = (
        club_queryset(request, ProposedChange).select_related("connection").filter(pk=pk).first()
    )
    if change is not None:
        if can_decide(request.user, request.club, change):
            return change
        if (
            allow_proposer
            and membership_in(request.user, request.club.pk)
            and change.connection.user_id == request.user.pk
        ):
            return change
    raise PermissionDenied(REFUSAL_CLUB_ADMIN)


@login_required
def change_detail(request, club_slug, pk):
    change = _decision_change(request, pk, allow_proposer=True)
    if not can_decide(request.user, request.club, change):
        return render(
            request,
            "agent_access/changes/detail.html",
            _detail_context(request, change, read_only=True),
        )
    if change.kind == "bundle" or change.parent_id:
        target_pk = change.parent_id if change.parent_id else change.pk
        return redirect("agent_access:bundle_detail", club_slug=club_slug, pk=target_pk)
    return render(
        request,
        "agent_access/changes/detail.html",
        _detail_context(request, change),
    )


@login_required
def change_edit(request, club_slug, pk):
    """Save edits to a pending change's payload (stored in edited_payload)."""
    change = _decision_change(request, pk)
    if change.status != ProposedChange.Status.PENDING:
        messages.info(request, f"This proposal is already {change.status}.")
        return redirect("agent_access:change_detail", club_slug=club_slug, pk=pk)
    if change.children.exists():
        messages.error(
            request,
            "Bundle parents cannot be edited. Edit each child on its own page.",
        )
        return redirect("agent_access:change_detail", club_slug=club_slug, pk=pk)
    try:
        get_kind(change.kind)
    except ChangeInvalid:
        messages.error(request, "This kind cannot be edited.")
        return redirect("agent_access:change_detail", club_slug=club_slug, pk=pk)

    if request.method == "POST":
        try:
            raw = _payload_from_post(request, change.effective_payload)
        except ChangeInvalid as exc:
            return render(
                request,
                "agent_access/changes/detail.html",
                _detail_context(
                    request,
                    change,
                    edit_errors=exc.errors or {},
                    edit_values=exc.errors or {},
                    posted=request.POST,
                ),
            )
        try:
            edit(change, request.user, raw)
            messages.success(request, "Edits saved.")
        except ChangeInvalid as exc:
            return render(
                request,
                "agent_access/changes/detail.html",
                _detail_context(
                    request,
                    change,
                    edit_errors=exc.errors or {},
                    edit_values=raw or {},
                    posted=request.POST,
                ),
            )
        return redirect("agent_access:change_detail", club_slug=club_slug, pk=pk)
    return redirect("agent_access:change_detail", club_slug=club_slug, pk=pk)


STALE_MESSAGE = (
    "This proposal changed after you opened it. Check the new content, then approve again."
)


@login_required
@require_POST
def change_approve(request, club_slug, pk):
    change = _decision_change(request, pk)
    expected = posted_revision(request)
    if change.status == ProposedChange.Status.PENDING and expected != change.revision:
        messages.error(request, STALE_MESSAGE)
        return redirect("agent_access:change_detail", club_slug=club_slug, pk=pk)
    try:
        try:
            kind = get_kind(change.kind)
        except ChangeInvalid:
            kind = None
        edited_raw = None
        if kind is not None:
            try:
                edited_raw = _payload_from_post(request, change.effective_payload)
            except ChangeInvalid as exc:
                return render(
                    request,
                    "agent_access/changes/detail.html",
                    _detail_context(
                        request,
                        change,
                        edit_errors=exc.errors or {},
                        edit_values=exc.errors or {},
                        posted=request.POST,
                    ),
                )
        approve(change, request.user, edited_raw=edited_raw, expected_revision=expected)
        messages.success(request, "Proposal approved.")
    except ChangeStale:
        messages.error(request, STALE_MESSAGE)
    except ChangeNotApplicable:
        change.refresh_from_db()
        messages.info(request, f"This proposal is already {change.status}.")
    except PlanLimitRefused as exc:
        flash_limit(request, exc.message)
    except (ChangeInvalid, ChangeNotUndoable, NotImplementedError) as exc:
        messages.error(request, str(exc))
        return render(
            request,
            "agent_access/changes/detail.html",
            _detail_context(
                request,
                change,
                edit_errors=getattr(exc, "errors", {}) or {},
                edit_values=edited_raw or {},
            ),
        )
    return redirect("agent_access:change_detail", club_slug=club_slug, pk=pk)


@login_required
@require_POST
def change_reject(request, club_slug, pk):
    change = _decision_change(request, pk)
    try:
        reject(change, request.user, reason=request.POST.get("reason", ""))
        messages.success(request, "Proposal rejected.")
    except ChangeNotApplicable:
        change.refresh_from_db()
        messages.info(request, f"This proposal is already {change.status}.")
    except (ChangeInvalid, ChangeNotUndoable, NotImplementedError) as exc:
        messages.error(request, str(exc))
    return redirect("agent_access:change_detail", club_slug=club_slug, pk=pk)


@login_required
@require_POST
def change_undo(request, club_slug, pk):
    change = _decision_change(request, pk)
    try:
        change = undo(change, request.user)
        note = (change.applied or {}).get("undo_note")
        messages.success(request, f"Proposal undone. {note}" if note else "Proposal undone.")
    except ChangeNotApplicable:
        change.refresh_from_db()
        messages.info(request, f"This proposal is already {change.status}.")
    except ChangeNotUndoable as exc:
        messages.error(request, str(exc))
    except (ChangeInvalid, NotImplementedError) as exc:
        messages.error(request, str(exc))
    return redirect("agent_access:change_detail", club_slug=club_slug, pk=pk)


@club_admin_required
@require_POST
def change_forward_to_site_admins(request, club_slug, pk):
    """Forward a feature_request proposal to site admins."""
    change = club_get_object_or_404(request, ProposedChange, pk=pk)

    try:
        forward_to_site_admins(change, request.user)
        messages.success(request, "Sent to the site admins.")
    except NotForwardable:
        messages.error(request, "Only feature requests can be forwarded.")
    except AlreadySent as exc:
        messages.info(request, f"Already sent to site admins on {exc.sent_at}.")
    except RateLimited as exc:
        messages.error(request, str(exc))

    return redirect("agent_access:change_detail", club_slug=club_slug, pk=pk)

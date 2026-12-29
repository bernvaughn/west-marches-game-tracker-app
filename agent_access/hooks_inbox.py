"""Review inbox sources: agent batches, proposed changes and proposed items."""

from __future__ import annotations

from django.db.models import Count, Exists, OuterRef
from django.template.loader import render_to_string
from django.urls import reverse

from accounts.permissions import is_club_admin, is_game_master
from accounts.review_inbox import (
    ALREADY_DECIDED,
    NOT_FOUND,
    OPEN_PAGE,
    InboxDecisionError,
    InboxItem,
)
from ledger.coins import format_coins

from .approvals import reviewable_changes
from .change_kinds import (
    ChangeInvalid,
    ChangeNotApplicable,
    ChangeNotUndoable,
    ChangeStale,
    can_decide,
    kind_feature_off,
)
from .change_kinds import get as get_kind
from .change_kinds.item import tag_rows
from .models import ProposedBatch, ProposedChange, ProposedItem, ProposedLine
from .previews import preview_for
from .services import changes as change_service
from .services import items_decide
from .services.bulk import row_label
from .services.confirm import ConfirmError, confirm_batch
from .services.plan_room import PlanLimitRefused
from .summary import change_summary
from .views.revision import posted_revision

PREVIEW_LINES = 20


def _pk(item_key):
    try:
        return int(item_key)
    except (TypeError, ValueError):
        raise InboxDecisionError(NOT_FOUND) from None


def _locked(model, request, item_key, pending):
    """Lock the row. Raise when it is missing or no longer pending."""
    pk = _pk(item_key)
    row = model.objects.for_club(request.club).select_for_update().filter(pk=pk).first()
    if row is None:
        raise InboxDecisionError(NOT_FOUND)
    if row.status != pending:
        raise InboxDecisionError(ALREADY_DECIDED)
    return row


def _agent(connection):
    return connection.proposed_by_label if connection is not None else "Agent"


def _change_title(kind, name):
    """Join kind and name, dropping a name prefix that repeats the kind."""
    if not name:
        return kind
    head, sep, rest = name.partition(": ")
    if sep and rest:
        kind_words = set(kind.casefold().split())
        head_words = head.casefold().split()
        if head_words and all(w in kind_words for w in head_words):
            return f"{kind}: {rest}"
    return f"{kind}: {name}"


class BatchSource:
    key = "agent_batches"
    label = "Agent batches"

    def visible(self, request):
        club = getattr(request, "club", None)
        return club is not None and is_game_master(request.user, club)

    def _pending(self, request):
        archived = ProposedLine.objects.filter(
            batch=OuterRef("pk"), character__archived_at__isnull=False
        )
        return (
            ProposedBatch.objects.for_club(request.club)
            .filter(status=ProposedBatch.Status.PENDING)
            .select_related("connection", "connection__user")
            .annotate(line_count=Count("lines"), has_archived=Exists(archived))
            .order_by("created", "pk")
        )

    def items(self, request):
        if not self.visible(request):
            return []
        return [
            InboxItem(
                source=self.key,
                item_key=str(b.pk),
                title=f"Batch #{b.pk}: {b.line_count} lines",
                who=_agent(b.connection),
                created=b.created,
                open_url=reverse("agent_access:batch_detail", args=[request.club.slug, b.pk]),
                quick_approve=not b.has_archived,
            )
            for b in self._pending(request)
        ]

    def preview(self, request, item_key):
        batch = self._pending(request).filter(pk=_pk(item_key)).first()
        if batch is None:
            raise InboxDecisionError(NOT_FOUND)
        lines = list(
            batch.lines.select_related(
                "character", "item", "proposed_item", "enchantment"
            ).order_by("pk")[: PREVIEW_LINES + 1]
        )
        rows = [
            {
                "line": line,
                "name": line.result_name,
                "coins": format_coins(line.coins) if line.coins else "",
            }
            for line in lines[:PREVIEW_LINES]
        ]
        return render_to_string(
            "agent_access/inbox/_batch.html",
            {
                "batch": batch,
                "rows": rows,
                "more": max(batch.line_count - PREVIEW_LINES, 0),
            },
            request=request,
        )

    def decide(self, request, item_key, action, reason):
        batch = _locked(ProposedBatch, request, item_key, ProposedBatch.Status.PENDING)
        if action == "reject":
            batch.status = ProposedBatch.Status.DISCARDED
            batch.save(update_fields=["status"])
            return f"Batch #{batch.pk} discarded."
        if batch.lines.filter(character__archived_at__isnull=False).exists():
            raise InboxDecisionError(OPEN_PAGE)
        try:
            entries = confirm_batch(
                club=request.club,
                batch_id=batch.pk,
                actor=request.user,
                confirm_archived=False,
            )
        except ConfirmError as exc:
            raise InboxDecisionError(" ".join(exc.messages)) from exc
        return f"Batch #{batch.pk} confirmed: {len(entries)} entries."


class ChangeSource:
    key = "proposed_changes"
    label = "Proposed changes"

    def visible(self, request):
        club = getattr(request, "club", None)
        return club is not None and reviewable_changes(request.user, club) is not None

    def _pending(self, request):
        changes = reviewable_changes(request.user, request.club)
        if changes is None:
            return ProposedChange.objects.none()
        return (
            changes.filter(status=ProposedChange.Status.PENDING)
            .select_related("connection", "connection__user")
            .order_by("created", "pk")
        )

    @staticmethod
    def _quick(change):
        try:
            get_kind(change.kind)
        except ChangeInvalid:
            return False
        return kind_feature_off(change) is None

    def items(self, request):
        out = []
        for c in self._pending(request):
            kind, name = row_label(c)
            out.append(
                InboxItem(
                    source=self.key,
                    item_key=str(c.pk),
                    title=_change_title(kind, name),
                    who=_agent(c.connection),
                    created=c.created,
                    open_url=reverse("agent_access:change_detail", args=[request.club.slug, c.pk]),
                    quick_approve=self._quick(c),
                    revision=c.revision,
                )
            )
        return out

    def preview(self, request, item_key):
        change = self._pending(request).filter(pk=_pk(item_key)).first()
        if change is None:
            raise InboxDecisionError(NOT_FOUND)
        kind, _name = row_label(change)
        children = [
            {"kind": row_label(child)[0], "name": row_label(child)[1]}
            for child in change.children.filter(status=ProposedChange.Status.PENDING).order_by("pk")
        ]
        return render_to_string(
            "agent_access/inbox/_change.html",
            {
                "change": change,
                "kind_label": kind,
                "summary": change_summary(change),
                "preview": preview_for(change),
                "children": children,
            },
            request=request,
        )

    def decide(self, request, item_key, action, reason):
        change = _locked(ProposedChange, request, item_key, ProposedChange.Status.PENDING)
        if change.parent_id is not None or not can_decide(request.user, request.club, change):
            raise InboxDecisionError(NOT_FOUND)
        try:
            if action == "approve":
                change_service.approve(
                    change, request.user, expected_revision=posted_revision(request)
                )
                return "Proposal approved."
            change_service.reject(change, request.user, reason=reason)
        except PlanLimitRefused as exc:
            raise InboxDecisionError(exc.message) from exc
        except ChangeStale as exc:
            raise InboxDecisionError(
                "This proposal changed after you opened it. "
                "Check the new content, then approve again."
            ) from exc
        except (ChangeNotApplicable, ChangeInvalid, ChangeNotUndoable) as exc:
            raise InboxDecisionError(str(exc)) from exc
        return "Proposal rejected."


class ItemSource:
    key = "proposed_items"
    label = "Proposed items"

    def visible(self, request):
        club = getattr(request, "club", None)
        return club is not None and is_club_admin(request.user, club)

    def _pending(self, request):
        return (
            ProposedItem.objects.for_club(request.club)
            .filter(status=ProposedItem.Status.PENDING)
            .select_related("connection", "connection__user")
            .order_by("created", "pk")
        )

    def items(self, request):
        if not self.visible(request):
            return []
        return [
            InboxItem(
                source=self.key,
                item_key=str(p.pk),
                title=p.name,
                who=_agent(p.connection),
                created=p.created,
                open_url=reverse(
                    "agent_access:proposed_item_detail", args=[request.club.slug, p.pk]
                ),
            )
            for p in self._pending(request)
        ]

    def preview(self, request, item_key):
        proposal = self._pending(request).filter(pk=_pk(item_key)).first()
        if proposal is None:
            raise InboxDecisionError(NOT_FOUND)
        return render_to_string(
            "agent_access/inbox/_item.html",
            {
                "p": proposal,
                "value_text": format_coins(proposal.value_cp) if proposal.value_cp else "",
                "tag_rows": tag_rows(request.club, proposal.tags),
            },
            request=request,
        )

    def decide(self, request, item_key, action, reason):
        proposal = _locked(ProposedItem, request, item_key, ProposedItem.Status.PENDING)
        try:
            if action == "approve":
                items_decide.approve_as_proposed(request.club, proposal.pk)
                return f"Approved. “{proposal.name}” is now in the catalogue."
            items_decide.reject(request.club, proposal.pk)
        except items_decide.AlreadyDecided as exc:
            raise InboxDecisionError(ALREADY_DECIDED) from exc
        except items_decide.ItemDecisionError as exc:
            raise InboxDecisionError(exc.message) from exc
        return "Proposal rejected."


BATCHES = BatchSource()
CHANGES = ChangeSource()
ITEMS = ItemSource()

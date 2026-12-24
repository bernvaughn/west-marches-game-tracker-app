"""Review inbox source for table updates. Approve needs the page, so only reject is quick."""

from django.core.exceptions import PermissionDenied
from django.urls import reverse
from django.utils.html import format_html, format_html_join

from accounts import review_inbox
from accounts.permissions import is_club_admin, is_game_master
from accounts.review_inbox import (
    ALREADY_DECIDED,
    NOT_FOUND,
    OPEN_PAGE,
    InboxDecisionError,
    InboxItem,
)
from ledger.coins import format_coins
from player_characters.models import Character

from .models import TableUpdate
from .table_access import can_finalize_table
from .table_updates import UpdateDecided, reject_update

RECAP_PREVIEW = 200


def _who(update):
    if update.proposed_by is not None:
        return update.proposed_by.display_name
    if update.connection is not None:
        return update.connection.proposed_by_label
    return "Agent"


class TableUpdateSource:
    key = "table_updates"
    label = "Table updates"

    def visible(self, request):
        club = getattr(request, "club", None)
        return club is not None and (
            is_game_master(request.user, club) or is_club_admin(request.user, club)
        )

    def _pending(self, request):
        rows = (
            TableUpdate.objects.for_club(request.club)
            .filter(status=TableUpdate.Status.PENDING)
            .select_related("table__session__club", "table__gm", "proposed_by", "connection")
            .order_by("created", "pk")
        )
        return [u for u in rows if can_finalize_table(request.user, u.table)]

    def items(self, request):
        if not self.visible(request):
            return []
        return [
            InboxItem(
                source=self.key,
                item_key=str(u.pk),
                title=f"{u.table.label}: {u.table.session.title}",
                who=_who(u),
                created=u.created,
                open_url=reverse(
                    "play_sessions:table_update",
                    args=[request.club.slug, u.table.session_id, u.pk],
                ),
                quick_approve=False,
                quick_reject=True,
            )
            for u in self._pending(request)
        ]

    def _find(self, request, item_key):
        try:
            pk = int(item_key)
        except (TypeError, ValueError):
            raise InboxDecisionError(NOT_FOUND) from None
        if not self.visible(request):
            raise InboxDecisionError(NOT_FOUND)
        for update in self._pending(request):
            if update.pk == pk:
                return update
        raise InboxDecisionError(NOT_FOUND)

    def preview(self, request, item_key):
        update = self._find(request, item_key)
        payload = update.payload
        names = dict(
            Character.objects.filter(
                club=request.club,
                pk__in=[line.get("character_id") for line in payload.get("characters", [])],
            ).values_list("pk", "name")
        )
        rows = []
        for line in payload.get("characters", []):
            bits = []
            if line.get("xp"):
                bits.append(f"{line['xp']} XP")
            if line.get("points"):
                bits.append(f"{line['points']} point{'' if line['points'] == 1 else 's'}")
            if line.get("coins_cp"):
                bits.append(format_coins(line["coins_cp"]))
            if line.get("items"):
                bits.append(f"{len(line['items'])} item{'' if len(line['items']) == 1 else 's'}")
            rows.append((names.get(line.get("character_id"), "Unknown"), ", ".join(bits) or "-"))
        recap = (payload.get("recap") or "")[:RECAP_PREVIEW]
        return format_html(
            "<ul>{}</ul><p>{}</p>",
            format_html_join("", "<li>{}: {}</li>", rows),
            recap,
        )

    def decide(self, request, item_key, action, reason):
        update = self._find(request, item_key)
        if action == "approve":
            raise InboxDecisionError(OPEN_PAGE)
        try:
            reject_update(update, request.user, reason or "")
        except UpdateDecided as exc:
            raise InboxDecisionError(ALREADY_DECIDED) from exc
        except PermissionDenied as exc:
            raise InboxDecisionError(NOT_FOUND) from exc
        return "Update rejected."


SOURCE = TableUpdateSource()


def register():
    review_inbox.register(SOURCE)

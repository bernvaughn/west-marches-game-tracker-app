from django.contrib import messages
from django.db import transaction
from django.http import Http404
from django.urls import reverse
from django.views.decorators.http import require_POST

from mail.sign_in_links import email_unavailable, send_sign_in_link
from mail.views.welcome import welcome_send_refusal

from .. import invites
from ..htmx import htmx_or_redirect, render_modal_or_page
from ..models import JoinRequest, Membership, WhitelistEntry
from ..permissions import club_admin_required
from ..plan_limits import LimitReached
from ..scoping import club_get_object_or_404
from .people import deactivate_membership, send_offer_email


def _toast(request, level, text):
    getattr(messages, level)(request, text, extra_tags=f"toast-{level}")


def _done(request):
    return htmx_or_redirect(request, reverse("accounts:whitelist", args=[request.club.slug]))


def _load(request, kind, pk):
    """Return (row, user) for the invite. 404 for another club or an unknown kind."""
    if kind == "offer":
        row = club_get_object_or_404(
            request,
            JoinRequest,
            pk=pk,
            source=JoinRequest.Source.EMAIL,
        )
        return row, row.user
    if kind == "account":
        row = club_get_object_or_404(request, WhitelistEntry, pk=pk)
        return row, _entry_user(request.club, row)
    raise Http404


def _entry_user(club, entry):
    membership = _entry_membership(club, entry)
    return membership.user if membership else None


def _entry_membership(club, entry):
    return (
        Membership.objects.current()
        .filter(club=club, user__email__iexact=entry.email)
        .select_related("user")
        .first()
    )


def _open_row(request, kind, row):
    """Return the matching open invite row, or None when it is joined, declined or gone."""
    for r in invites.invite_rows(request.club):
        if r.kind == kind and r.pk == row.pk:
            return r if r.can_resend else None
    return None


@club_admin_required
@require_POST
def invite_resend(request, club_slug, kind, pk):
    row, user = _load(request, kind, pk)
    invite = _open_row(request, kind, row)
    email = user.email if user else getattr(row, "email", "")
    if invite is None or user is None:
        _toast(request, "error", f"{email} already joined.")
        return _done(request)
    refusal = welcome_send_refusal(user)
    if refusal:
        _toast(request, "error", refusal)
        return _done(request)
    if kind == "account":
        if not user.must_change_password:
            _toast(request, "error", f"{email} already set a password.")
            return _done(request)
        if email_unavailable(user.email):
            _toast(request, "warning", "Email is not available for this address.")
            return _done(request)
        result = send_sign_in_link(request, user, club=request.club)
        if result.status != "queued":
            _toast(request, "warning", "Email is not available for this address.")
            return _done(request)
    else:
        try:
            offer = invites.offer_by_email(
                request.club,
                user.email,
                created_by=request.user,
                is_game_master=row.is_game_master,
                is_club_admin=row.is_club_admin,
                character_name=row.character_name,
            )
        except (invites.InviteError, LimitReached) as exc:
            _toast(request, "error", exc.message)
            return _done(request)
        send_offer_email(request, offer)
    _toast(request, "success", "Sent again.")
    return _done(request)


@club_admin_required
@require_POST
def invite_remove(request, club_slug, kind, pk):
    row, user = _load(request, kind, pk)
    invite = _open_row(request, kind, row)
    email = user.email if user else row.email
    if invite is None or not invite.can_remove:
        _toast(request, "error", f"{email} already joined.")
        return _done(request)
    if request.POST.get("confirm") != "1":
        ctx = {
            "club": request.club,
            "email": email,
            "kind": kind,
            "confirm_url": reverse("accounts:invite_remove", args=[request.club.slug, kind, pk]),
            "back": reverse("accounts:whitelist", args=[request.club.slug]),
        }
        return render_modal_or_page(
            request,
            "accounts/invites/_remove_confirm.html",
            "accounts/invites/remove_confirm.html",
            ctx,
        )
    if kind == "offer":
        try:
            invites.withdraw(row, by=request.user)
        except invites.InviteError as exc:
            _toast(request, "error", exc.message)
            return _done(request)
    else:
        if user.last_login is not None or user.pk in (request.user.pk, request.club.owner_id):
            _toast(request, "error", f"{email} cannot be removed.")
            return _done(request)
        with transaction.atomic():
            error = deactivate_membership(
                request.club,
                _entry_membership(request.club, row),
                by=request.user,
                reason=Membership.Reason.REMOVED,
            )
            if error:
                _toast(request, "error", error)
                return _done(request)
            row.delete()
    _toast(request, "success", f"Removed {email}.")
    return _done(request)

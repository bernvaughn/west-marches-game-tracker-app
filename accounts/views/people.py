import datetime

from django.conf import settings
from django.contrib import messages
from django.db import transaction
from django.db.models import DateTimeField, IntegerField, Max, OuterRef, Q, Subquery, Sum, Value
from django.db.models.functions import Coalesce, Lower, NullIf
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.cache import add_never_cache_headers
from django.utils.html import format_html
from django.views.decorators.http import require_http_methods

from agent_access.revocation import revoke_for_user_in_club
from core.sorting import sort_from_request
from downtime.models import DowntimePointEntry
from mail.builders import render_email
from mail.feature_gate import blocked_feature
from mail.models import EmailMessage, OneTimeToken
from mail.service import queue_email
from mail.suppression import is_suppressed
from mail.tokens import issue, revoke_older
from play_sessions.models import SessionAttendance
from play_sessions.new_character_points import grant_new_character_points
from player_characters.models import Character
from player_characters.xp_levels import base_xp
from sandbox.conf import demo_mode

from .. import activity, bulk_invites, invites
from ..forms.people import BulkInviteForm, DeactivateForm, RolesForm, WhitelistForm
from ..htmx import hx_response, is_htmx, render_modal_or_page
from ..models import Membership, User
from ..passwords import (
    TEMPORARY_PASSWORD_TTL,
    discard_temporary_password,
    get_or_create_member,
    temporary_password_expired,
)
from ..permissions import (
    RESET_EMAIL,
    RESET_TEMPORARY,
    can_see_email,
    club_admin_required,
    club_member_required,
    is_club_admin,
    is_game_master,
)
from ..plan_limits import LimitReached, require_room
from ..ratelimit import rate_limit
from ..scoping import club_get_object_or_404, club_queryset

PEOPLE_SORT = {
    "name": Lower(Coalesce(NullIf("user__display_name", Value("")), "user__email")),
    "joined": "created",
    "last_played": "last_played",
}

NEVER = datetime.datetime(1970, 1, 1, tzinfo=datetime.UTC)
# Staff only. A member who never visited counts as the oldest, in both sort orders.
STAFF_SORT = {
    "last_visit": Coalesce("last_seen", Value(NEVER, output_field=DateTimeField())),
    "points": "unspent_points",
}


def _set_reset_modes(actor, members):
    """Set ``.reset_mode`` on each member in two queries. Same rule as ``password_reset_mode``."""
    user_ids = {m.user_id for m in members}
    clubs = {}
    for user_id, club_id in (
        Membership.objects.current().filter(user_id__in=user_ids).values_list("user_id", "club_id")
    ):
        clubs.setdefault(user_id, set()).add(club_id)
    admin_clubs = set(
        Membership.objects.current()
        .filter(user=actor, is_club_admin=True)
        .values_list("club_id", flat=True)
    )
    for m in members:
        target = m.user
        if actor.is_superuser:
            allowed = True
        else:
            target_clubs = clubs.get(target.pk, set())
            allowed = not target.is_superuser and bool(target_clubs) and target_clubs <= admin_clubs
        if not allowed:
            m.reset_mode = None
        elif actor.is_superuser or target.must_change_password:
            m.reset_mode = RESET_TEMPORARY
        else:
            m.reset_mode = RESET_EMAIL
    return members


HIDDEN_PASSWORD_GRACE = datetime.timedelta(minutes=2)


def _temp_password_state(m, now):
    """None, "active" or "expired": the state of a temporary password an admin saw."""
    user = m.user
    if not user.has_usable_password():
        return None
    first_welcome = getattr(m, "first_welcome_at", None)
    expires = user.temporary_password_expires_at
    if (
        first_welcome is not None
        and first_welcome <= user.date_joined + HIDDEN_PASSWORD_GRACE
        and expires is not None
        and expires <= user.date_joined + TEMPORARY_PASSWORD_TTL + HIDDEN_PASSWORD_GRACE
    ):
        return None  # an old link-path row: the password was never shown
    return "expired" if temporary_password_expired(user, now) else "active"


def _sign_in_state(m, now):
    """Sign-in state of a member who has no password yet, else None. Runs no query."""
    user = m.user
    if not user.must_change_password:
        return None
    if m.link_expires_at is None:
        link = "none"
    elif m.link_used_at is None and m.link_expires_at > now:
        link = "active"
    else:
        link = "expired"
    return {
        "temp_password": _temp_password_state(m, now),
        "link": link,
        "link_expires_at": m.link_expires_at,
    }


@club_member_required
def member_list(request, club_slug):
    last_played = (
        SessionAttendance.objects.filter(
            character__owner=OuterRef("pk"), played=True, session__cancelled=False
        )
        .order_by()
        .values("character__owner")
        .annotate(last=Max("session__starts_at"))
        .values("last")
    )
    members = (
        club_queryset(request, Membership)
        .select_related("user")
        .prefetch_related("characters")
        .annotate(last_played=Subquery(last_played))
    )
    show_email = can_see_email(request.user, request.club)
    admin = is_club_admin(request.user, request.club)
    staff = admin or is_game_master(request.user, request.club)
    fields = {**PEOPLE_SORT, **STAFF_SORT} if staff else PEOPLE_SORT
    if staff:
        points = (
            DowntimePointEntry.objects.filter(
                character__owner=OuterRef("pk"),
                character__archived_at__isnull=True,
                character__died_on__isnull=True,
            )
            .order_by()
            .values("character__owner")
            .annotate(total=Sum("delta"))
            .values("total")
        )
        members = members.annotate(
            unspent_points=Coalesce(Subquery(points, output_field=IntegerField()), 0)
        )
    q = request.GET.get("q", "").strip()
    if q:
        match = Q(user__display_name__icontains=q)
        if show_email:
            match |= Q(user__email__icontains=q)
        members = members.filter(match)
    sort = sort_from_request(request, fields, "name")
    members = members.order_by(*sort.order_by)
    if show_email:
        latest = OneTimeToken.objects.filter(
            Q(club=request.club) | Q(club__isnull=True), purpose="welcome", user=OuterRef("user")
        ).order_by("-created", "-pk")
        first_welcome = (
            EmailMessage.objects.filter(user=OuterRef("user"), kind="welcome")
            .exclude(status="failed")
            .order_by("created", "pk")
        )
        members = list(
            members.annotate(
                first_welcome_at=Subquery(first_welcome.values("created")[:1]),
                link_expires_at=Subquery(latest.values("expires_at")[:1]),
                link_used_at=Subquery(latest.values("used_at")[:1]),
            )
        )
        now = timezone.now()
        for m in members:
            m.sign_in = _sign_in_state(m, now)
        _set_reset_modes(request.user, members)
    if request.GET.get("sort") in fields:
        members = list(members)  # a chosen column keeps its order; only add the badges
        status = activity.statuses(request.club, members)
        for m in members:
            m.status = status[m.pk]
    else:
        members = activity.mark(request.club, members)  # stable: names stay in order
    if not admin:
        members = [m for m in members if m.status != activity.DEACTIVATED]
    status_filter = ""
    if admin and request.GET.get("status") == "deactivated":
        status_filter = "deactivated"
        members = [m for m in members if m.status == activity.DEACTIVATED]
    if admin:
        for m in members:
            if m.status == activity.DEACTIVATED:
                m.left_characters = [
                    c for c in m.characters.all() if c.died_on is None and c.archived_at is None
                ]
    ctx = {
        "status_filter": status_filter,
        "members": members,
        "show_email": show_email,
        "show_inactive": staff,
        "is_admin": admin,
        "show_quiet": staff,
        "table_cols": 5 + (2 if staff else 0) + (2 if show_email else 0),
        "q": q,
        "sort": sort,
    }
    return render(request, "accounts/people/member_list.html", ctx)


def _whitelist_page(request, form, bulk_form=None, **extra):
    ctx = {
        "form": form,
        "bulk_form": bulk_form or BulkInviteForm(),
        "rows": invites.invite_rows(request.club),
        **extra,
    }
    return render(request, "accounts/people/whitelist.html", ctx)


def _queue_welcome_email(club, user, request_user):
    """Queue a welcome email with a sign-in link for the user.

    Returns (status, message, token_or_None) where status is "queued", "refused", or "failed".
    """
    # Revoke older welcome tokens for this user/club
    revoke_older("welcome", user, club)

    # Issue a new 7-day welcome token
    raw_token = issue("welcome", user, club=club)

    # Build the welcome link (public URL)
    from django.urls import reverse

    welcome_link = request_user.build_absolute_uri(
        reverse("mail_public:welcome_set_password", args=[raw_token])
    )

    # Build email content
    subject, text, html = render_email(
        "welcome",
        "welcome",
        {
            "subject": f"Welcome to {club.name}",
            "user": user,
            "club": club,
            "welcome_link": welcome_link,
        },
        club,
    )

    # Queue the email
    result = queue_email(
        kind="welcome",
        to=user.email,
        club=club,
        subject=subject,
        text=text,
        html=html,
        user=user,
    )

    return result.status, result.message, raw_token if result.status == "queued" else None


def welcome_refusal_reason(club, email):
    """Say in plain words why `queue_email` refused a welcome email. Same order as the service."""
    if demo_mode():
        return "Email is off in the demo"
    if is_suppressed(email.strip().lower()):
        return "That address cannot get email"
    feature = blocked_feature("welcome", club)
    if feature:
        return "Email of this kind is switched off for this club"
    return "The email was not sent"


def send_offer_email(request, offer):
    """Queue the "invited you to join" email for an offer. Warn when it cannot go out."""
    if offer.is_club_admin and offer.is_game_master:
        join_as = "a club admin and game master"
    elif offer.is_club_admin:
        join_as = "a club admin"
    elif offer.is_game_master:
        join_as = "a game master"
    else:
        join_as = "a player"
    user = offer.user
    club = request.club
    subject, text, html = render_email(
        "added_to_club",
        "added_to_club",
        {
            "subject": f"{club.name} invited you to join",
            "club": club,
            "inviter_name": (request.user.display_name or "").strip(),
            "offer": offer,
            "accept_url": request.build_absolute_uri(reverse("offer_accept", args=[offer.pk])),
            "join_as": join_as,
        },
        club,
    )
    result = queue_email(
        kind="welcome",
        to=user.email,
        club=club,
        subject=subject,
        text=text,
        html=html,
        user=user,
    )
    if result.status == "refused":
        err = (
            result.message.last_error
            if result.message
            else "Email is disabled or address is suppressed"
        )
        messages.warning(request, f"Could not send notification: {err}.")
    elif result.status == "failed":
        messages.warning(
            request,
            "Could not send notification: "
            f"{result.message.last_error if result.message else 'Email is disabled'}.",
        )


def deactivate_membership(club, membership, *, by, reason, note=""):
    """End a membership and clear its roles. Return an error text, or None when it worked."""
    with transaction.atomic():
        current = Membership.objects.current().select_for_update().filter(club=club)
        admins = {m.pk for m in current if m.is_club_admin}
        if admins == {membership.pk}:
            return "This club needs at least one club admin."
        current.filter(pk=membership.pk).update(
            deactivated_at=timezone.now(),
            deactivated_by=by,
            deactivated_reason=reason,
            deactivated_note=note,
            is_club_admin=False,
            is_game_master=False,
        )
        revoke_for_user_in_club(membership.user, club, "membership_deactivated")
    return None


def _bulk_invite(request):
    """Invite a pasted list. A bad line, a repeat or a full plan stops the whole batch."""
    form = BulkInviteForm(request.POST)
    if not form.is_valid():
        return _whitelist_page(request, WhitelistForm(), form)
    club = request.club
    data = form.cleaned_data

    def queue_welcome(user):
        status, message, _token = _queue_welcome_email(club, user, request)
        if status == "refused":
            return status, welcome_refusal_reason(club, user.email).rstrip(".")
        if status == "failed":
            return status, (message.last_error if message else "Email is disabled").rstrip(".")
        discard_temporary_password(user)
        return status, ""

    try:
        parsed = bulk_invites.check(club, data["lines"])
        results = bulk_invites.run(
            club,
            parsed,
            role=data["role"],
            created_by=request.user,
            send_welcome=data["send_welcome_link"],
            queue_welcome=queue_welcome,
            send_offer=lambda offer: send_offer_email(request, offer),
        )
    except bulk_invites.BatchRefused as refused:
        for number, text in refused.errors:
            form.add_error("lines", f"Line {number}: {text}" if number else text)
        return _whitelist_page(
            request, WhitelistForm(), form, plan_notice=refused.plan_notice or None
        )
    response = _whitelist_page(
        request,
        WhitelistForm(),
        bulk_results=results,
        bulk_has_password=any(r.temp_password for r in results),
    )
    add_never_cache_headers(response)
    return response


@club_admin_required
@rate_limit(
    prefix="whitelist",
    limit=lambda: settings.RATELIMIT_WHITELIST_ATTEMPTS,
    window=lambda: settings.RATELIMIT_WHITELIST_WINDOW,
    key_func=lambda req, club_slug: str(req.user.id),
    count_methods=("POST",),
    html_429=True,
)
def whitelist(request, club_slug):
    if request.method != "POST":
        return _whitelist_page(request, WhitelistForm())
    if "bulk-lines" in request.POST:
        return _bulk_invite(request)
    form = WhitelistForm(request.POST)
    if not form.is_valid():
        return _whitelist_page(request, form)
    data = form.cleaned_data
    email = data["email"]
    members = Membership.objects.current().filter(club=request.club)
    if members.filter(user__email__iexact=email).exists():
        messages.info(request, f"{email} is already a member of this club.")
        return redirect("accounts:whitelist", club_slug=request.club.slug)

    user = User.objects.filter(email__iexact=email).first()
    if user is not None:
        # An existing account becomes an offer, not a membership: the person
        # accepts (or declines) before joining the club.
        try:
            offer = invites.offer_by_email(
                request.club,
                email,
                created_by=request.user,
                is_game_master=data["is_game_master"],
                is_club_admin=data["is_club_admin"],
                character_name=data["character_name"],
            )
        except LimitReached as exc:
            return _whitelist_page(request, form, plan_notice=exc.message)
        except invites.InviteError as err:
            form.add_error("email", err.message)
            return _whitelist_page(request, form)

        send_offer_email(request, offer)
        messages.success(
            request, f"We asked {email} to join. They will see the invitation when they sign in."
        )
        return redirect("accounts:whitelist", club_slug=request.club.slug)

    # New account created - check if we should send welcome link
    send_welcome_link = data.get("send_welcome_link", False)
    try:
        with transaction.atomic():
            membership, temp = get_or_create_member(
                request.club,
                email,
                data["display_name"],
                is_club_admin=data["is_club_admin"],
                is_game_master=data["is_game_master"],
            )
            if data["character_name"].strip():
                require_room(request.club, "characters")
                level = request.club.starting_level if request.club.require_starting_level else None
                character = Character.objects.create(
                    club=request.club,
                    owner=membership,
                    name=data["character_name"].strip(),
                    level=level,
                    xp=base_xp(level),
                )
                grant_new_character_points(character, request.user)
    except LimitReached as exc:
        return _whitelist_page(request, form, plan_notice=exc.message)

    if send_welcome_link:
        status, message, token = _queue_welcome_email(request.club, membership.user, request)
        if status == "queued":
            discard_temporary_password(membership.user)
            messages.success(
                request,
                f"Sign-in link queued for {email}. "
                "The link works for 7 days. No temporary password was shown.",
            )
            return redirect("accounts:whitelist", club_slug=request.club.slug)
        elif status == "refused":
            reason = welcome_refusal_reason(request.club, email).rstrip(".")
            messages.warning(
                request,
                f"Could not send welcome email: {reason}. Temporary password shown below.",
            )
        elif status == "failed":
            reason = (message.last_error if message else "Email is disabled").rstrip(".")
            messages.warning(
                request,
                f"Could not send welcome email: {reason}. Temporary password shown below.",
            )
        # Fall through to show temporary password

    # Default behavior: show temporary password
    response = _whitelist_page(
        request, WhitelistForm(), temp_password=temp, temp_user=membership.user
    )
    add_never_cache_headers(response)
    return response


class _LastAdmin(Exception):
    """Raised inside the atomic block when a change would leave the club with no admin."""


_OWNER_ADMIN_TEXT = "The club owner is always a club admin."


def _owner_admin_locked(request, membership):
    """True when this actor may not clear the owner's club admin flag."""
    return (
        membership.is_club_admin
        and membership.user_id == request.club.owner_id
        and request.user.pk != request.club.owner_id
        and not request.user.is_superuser
    )


def _lock_admin_field(form):
    field = form.fields["is_club_admin"]
    field.disabled = True
    field.help_text = _OWNER_ADMIN_TEXT


@club_admin_required
@require_http_methods(["GET", "POST"])
def member_roles(request, club_slug, pk):
    membership = club_get_object_or_404(request, Membership, pk=pk, deactivated_at__isnull=True)
    who = membership.user.display_name or membership.user.email
    locked = _owner_admin_locked(request, membership)

    if request.method == "POST":
        form = RolesForm(request.POST, initial={"is_club_admin": membership.is_club_admin})
        owner_error = None
        if locked:
            _lock_admin_field(form)
            if not form.data.get("is_club_admin"):
                owner_error = _OWNER_ADMIN_TEXT
        if owner_error is None and form.is_valid():
            try:
                with transaction.atomic():
                    memberships = list(
                        Membership.objects.current().select_for_update().filter(club=request.club)
                    )
                    target = next(m for m in memberships if m.pk == membership.pk)
                    was_admin = target.is_club_admin
                    target.is_club_admin = form.cleaned_data["is_club_admin"]
                    was_gm = target.is_game_master
                    target.is_game_master = form.cleaned_data["is_game_master"]
                    admins = sum(1 for m in memberships if m.is_club_admin)
                    if was_admin and not target.is_club_admin and admins == 0:
                        raise _LastAdmin(
                            "This club needs at least one club admin. "
                            "Make someone else a club admin first."
                        )
                    target.save(update_fields=["is_club_admin", "is_game_master"])
                    if was_gm and not target.is_game_master:
                        revoke_for_user_in_club(target.user, request.club, "role_removed")
            except _LastAdmin as exc:
                return render_modal_or_page(
                    request,
                    "accounts/people/_roles_modal.html",
                    "accounts/people/roles.html",
                    {
                        "form": form,
                        "membership": membership,
                        "who": who,
                        "error": str(exc),
                        "locked": locked,
                    },
                )
            if is_htmx(request):
                return hx_response(
                    trigger={
                        "appModalClose": True,
                        "peopleChanged": True,
                        "toast": {
                            "message": f"Roles updated for {who}.",
                            "type": "success",
                        },
                    }
                )
            messages.success(request, f"Roles updated for {who}.")
            return redirect("accounts:index", club_slug=request.club.slug)
        if owner_error:
            return render_modal_or_page(
                request,
                "accounts/people/_roles_modal.html",
                "accounts/people/roles.html",
                {
                    "form": form,
                    "membership": membership,
                    "who": who,
                    "error": owner_error,
                    "locked": locked,
                },
            )
    else:
        form = RolesForm(
            initial={
                "is_club_admin": membership.is_club_admin,
                "is_game_master": membership.is_game_master,
            }
        )
        if locked:
            _lock_admin_field(form)
    ctx = {
        "form": form,
        "membership": membership,
        "who": who,
        "locked": locked,
    }
    return render_modal_or_page(
        request,
        "accounts/people/_roles_modal.html",
        "accounts/people/roles.html",
        ctx,
    )


@club_admin_required
@require_http_methods(["GET", "POST"])
def member_deactivate(request, club_slug, pk):
    membership = club_get_object_or_404(request, Membership, pk=pk)
    who = membership.user.display_name or membership.user.email
    error = ""
    if membership.user_id == request.user.id:
        error = "You cannot deactivate yourself."
    elif membership.user_id == request.club.owner_id:
        error = "You cannot deactivate the club owner."
    elif membership.deactivated_at is not None:
        error = f"{who} is already deactivated."
    form = DeactivateForm(request.POST or None)
    if request.method == "POST" and not error and form.is_valid():
        # Roles are cleared so every admin and game master check stops at once.
        error = deactivate_membership(
            request.club,
            membership,
            by=request.user,
            reason=form.cleaned_data["reason"],
            note=form.cleaned_data["note"],
        )
        if not error:
            living = Character.objects.filter(owner=membership).living().not_archived().count()
            if living:
                url = reverse("accounts:member_archive_characters", args=[club_slug, membership.pk])
                messages.success(
                    request,
                    format_html(
                        '{} was deactivated. <a href="{}">Archive their characters ({})</a>',
                        who,
                        url,
                        living,
                    ),
                )
            else:
                messages.success(request, f"{who} was deactivated.")
            return redirect("accounts:index", club_slug=request.club.slug)
    ctx = {"form": form, "who": who, "error": error}
    return render(request, "accounts/people/deactivate.html", ctx)


@club_admin_required
@require_http_methods(["POST"])
def member_reactivate(request, club_slug, pk):
    membership = club_get_object_or_404(request, Membership, pk=pk)
    who = membership.user.display_name or membership.user.email
    if membership.deactivated_at is not None:
        try:
            with transaction.atomic():
                require_room(request.club, "players")
                membership.reactivate()
        except LimitReached as exc:
            messages.error(request, exc.message)
        else:
            messages.success(request, f"{who} was reactivated.")
    return redirect("accounts:index", club_slug=request.club.slug)

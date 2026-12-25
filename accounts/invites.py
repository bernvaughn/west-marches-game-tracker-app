"""Invite links, join requests and email offers to join a club."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.db.models.functions import Lower
from django.utils import timezone

from .models import ClubInviteLink, JoinRequest, Membership, User, WhitelistEntry
from .names import person_label
from .passwords import get_or_create_member
from .plan_limits import LimitReached, require_room

LINK_DAYS = (1, 7, 30)
DEFAULT_LINK_DAYS = 7
OFFER_DAYS = 14

Status = JoinRequest.Status
Source = JoinRequest.Source


class InviteError(Exception):
    def __init__(self, message):
        self.message = message
        super().__init__(message)


def links_enabled():
    return not settings.DEMO_MODE


def create_link(club, *, created_by, days=DEFAULT_LINK_DAYS, label="", auto_approve=False):
    if not links_enabled():
        raise InviteError("Invite links are off in the demo.")
    if days not in LINK_DAYS:
        raise InviteError("Pick 1, 7 or 30 days.")
    return ClubInviteLink.objects.create(
        club=club,
        created_by=created_by,
        label=(label or "").strip(),
        auto_approve=bool(auto_approve),
        expires_at=timezone.now() + timedelta(days=days),
    )


def set_auto_approve(link, on):
    link.auto_approve = bool(on)
    link.save(update_fields=["auto_approve"])
    return link


def disable_link(link):
    if link.disabled_at is None:
        link.disabled_at = timezone.now()
        link.save(update_fields=["disabled_at"])
    return link


def live_link(token):
    if not links_enabled():
        return None
    link = ClubInviteLink.objects.select_related("club").filter(token=token).first()
    if link is None or not link.is_live() or link.club.is_archived:
        return None
    return link


def _is_member(club, user):
    return Membership.objects.current().filter(club=club, user=user).exists()


def _expire_stale_offers(club, user):
    JoinRequest.objects.filter(
        club=club,
        user=user,
        source=Source.EMAIL,
        status=Status.PENDING,
        expires_at__lte=timezone.now(),
    ).update(status=Status.EXPIRED)


def request_to_join(link, user):
    if link is None or not link.is_live() or link.club.is_archived:
        raise InviteError("This link no longer works.")
    club = link.club
    if _is_member(club, user):
        raise InviteError("You are already in this club.")
    with transaction.atomic():
        _expire_stale_offers(club, user)
        pending = JoinRequest.objects.filter(club=club, user=user, status=Status.PENDING).first()
        if pending is not None:
            if pending.source == Source.EMAIL:
                raise InviteError("This club invited you. Accept it on your home page.")
            return pending
        return JoinRequest.objects.create(
            club=club, user=user, source=Source.LINK, link=link, created_by=user
        )


def _pending_link_request(join_request):
    if join_request.source != Source.LINK or join_request.status != Status.PENDING:
        raise InviteError("This request is not waiting for an answer.")


def approve(join_request, *, by):
    with transaction.atomic():
        jr = (
            JoinRequest.objects.select_for_update()
            .select_related("user", "club")
            .get(pk=join_request.pk)
        )
        _pending_link_request(jr)
        if jr.user.email_unconfirmed_since is not None:
            raise InviteError("That person has not confirmed their email yet.")
        membership, _ = get_or_create_member(
            jr.club,
            jr.user.email,
            is_club_admin=jr.is_club_admin,
            is_game_master=jr.is_game_master,
        )
        _decide(jr, Status.APPROVED, by)
    join_request.status = jr.status
    join_request.decided_at, join_request.decided_by = jr.decided_at, jr.decided_by
    return membership


def auto_approve(user, club):
    """Approve the person's pending link request when the link allows it.

    Returns the approved JoinRequest, or None when the request stays pending.
    """
    jr = (
        JoinRequest.objects.filter(club=club, user=user, source=Source.LINK, status=Status.PENDING)
        .select_related("link", "club")
        .first()
    )
    if jr is None or jr.link is None or not jr.link.auto_approve:
        return None
    if not jr.link.is_live() or jr.club.is_archived:
        return None
    if jr.is_game_master or jr.is_club_admin:
        return None
    try:
        approve(jr, by=None)
    except (LimitReached, InviteError):
        return None
    return jr


def decline(join_request, *, by):
    with transaction.atomic():
        jr = JoinRequest.objects.select_for_update().get(pk=join_request.pk)
        _pending_link_request(jr)
        _decide(jr, Status.DECLINED, by)
    join_request.status = jr.status
    join_request.decided_at, join_request.decided_by = jr.decided_at, jr.decided_by
    return join_request


def _decide(jr, status, by):
    jr.status = status
    jr.decided_at = timezone.now()
    jr.decided_by = by
    jr.save(update_fields=["status", "decided_at", "decided_by"])


def offer_by_email(
    club,
    email,
    *,
    created_by,
    is_game_master=False,
    is_club_admin=False,
    character_name="",
):
    user = User.objects.filter(email__iexact=(email or "").strip()).first()
    if user is None:
        raise InviteError("No account uses that email.")
    if _is_member(club, user):
        raise InviteError("That person is already in this club.")
    if user.email_unconfirmed_since is not None:
        raise InviteError(
            "That person has not confirmed their email yet. Ask them to open the link in the "
            "confirmation email, then add them again."
        )
    with transaction.atomic():
        _expire_stale_offers(club, user)
        pending = JoinRequest.objects.filter(club=club, user=user, status=Status.PENDING).first()
        if pending is not None and pending.source == Source.LINK:
            raise InviteError("That person asked to join. Approve it on Waiting to join.")
        require_room(club, "players")
        expires_at = timezone.now() + timedelta(days=OFFER_DAYS)
        if pending is not None:
            pending.is_game_master = is_game_master
            pending.is_club_admin = is_club_admin
            pending.character_name = (character_name or "").strip()
            pending.expires_at = expires_at
            pending.save(
                update_fields=["is_game_master", "is_club_admin", "character_name", "expires_at"]
            )
            return pending
        return JoinRequest.objects.create(
            club=club,
            user=user,
            source=Source.EMAIL,
            is_game_master=is_game_master,
            is_club_admin=is_club_admin,
            character_name=(character_name or "").strip(),
            created_by=created_by,
            expires_at=expires_at,
        )


def _check_offer(offer, user):
    if offer.user_id != user.pk or offer.source != Source.EMAIL:
        raise InviteError("This invitation is not for you.")
    if offer.status != Status.PENDING:
        raise InviteError("This invitation is no longer open.")
    if offer.is_expired():
        offer.status = Status.EXPIRED
        offer.save(update_fields=["status"])
        return False
    return True


def accept_offer(offer, user):
    from play_sessions.new_character_points import grant_new_character_points
    from player_characters.models import Character
    from player_characters.xp_levels import base_xp

    expired = False
    with transaction.atomic():
        locked = JoinRequest.objects.select_for_update().select_related("club").get(pk=offer.pk)
        if User.objects.filter(pk=user.pk, email_unconfirmed_since__isnull=False).exists():
            raise InviteError("Confirm your email first. Open the link in the confirmation email.")
        if _check_offer(locked, user):
            membership, _ = get_or_create_member(
                locked.club,
                user.email,
                is_club_admin=locked.is_club_admin,
                is_game_master=locked.is_game_master,
            )
            if locked.character_name:
                require_room(locked.club, "characters")
                level = locked.club.starting_level if locked.club.require_starting_level else None
                character = Character.objects.create(
                    club=locked.club,
                    owner=membership,
                    name=locked.character_name,
                    level=level,
                    xp=base_xp(level),
                )
                grant_new_character_points(character, user)
            _decide(locked, Status.APPROVED, user)
            offer.status = locked.status
            return membership
        expired = True
    if expired:
        offer.status = Status.EXPIRED
        raise InviteError("This invitation has expired.")


def decline_offer(offer, user):
    expired = False
    with transaction.atomic():
        locked = JoinRequest.objects.select_for_update().get(pk=offer.pk)
        if _check_offer(locked, user):
            _decide(locked, Status.DECLINED, user)
            offer.status = locked.status
            return offer
        expired = True
    if expired:
        offer.status = Status.EXPIRED
        raise InviteError("This invitation has expired.")


def count_pending_for_club(club):
    """Count the requests `pending_for_club` lists, with one cheap query."""
    return (
        JoinRequest.objects.for_club(club)
        .filter(
            source=Source.LINK,
            status=Status.PENDING,
            user__email_unconfirmed_since__isnull=True,
        )
        .count()
    )


def pending_for_club(club):
    return (
        JoinRequest.objects.for_club(club)
        .filter(
            source=Source.LINK,
            status=Status.PENDING,
            user__email_unconfirmed_since__isnull=True,
        )
        .select_related("user")
        .order_by("created_at")
    )


def unconfirmed_for_club(club):
    """Link requests that wait on the person to confirm their email."""
    return (
        JoinRequest.objects.for_club(club)
        .filter(
            source=Source.LINK,
            status=Status.PENDING,
            user__email_unconfirmed_since__isnull=False,
        )
        .select_related("user", "link")
        .order_by("created_at")
    )


def pending_for_user(user):
    return JoinRequest.objects.filter(
        user=user,
        source=Source.EMAIL,
        status=Status.PENDING,
        expires_at__gt=timezone.now(),
        club__archived_at__isnull=True,
    ).select_related("club")


def withdraw(offer, *, by):
    """Take back an email offer that nobody answered yet."""
    with transaction.atomic():
        jr = JoinRequest.objects.select_for_update().get(pk=offer.pk)
        if jr.source != Source.EMAIL or jr.status not in (Status.PENDING, Status.EXPIRED):
            raise InviteError("This invitation is no longer open.")
        _decide(jr, Status.WITHDRAWN, by)
        # An older expired offer to the same person must not show up once this one is gone.
        JoinRequest.objects.filter(
            club_id=jr.club_id, user_id=jr.user_id, source=Source.EMAIL, status=Status.EXPIRED
        ).update(status=Status.WITHDRAWN, decided_at=jr.decided_at, decided_by=by)
    offer.status = jr.status
    return offer


@dataclass
class InviteRow:
    kind: str  # "offer" or "account"
    pk: int
    email: str
    invited: datetime
    status: str  # invited, joined, expired or declined
    can_resend: bool = False
    can_remove: bool = False
    email_failed: bool = False
    show_link_pk: int | None = None
    name: str = ""
    is_club_admin: bool = False
    is_game_master: bool = False

    @property
    def role_text(self):
        roles = []
        if self.is_club_admin:
            roles.append("Club admin")
        if self.is_game_master:
            roles.append("Game master")
        return ", ".join(roles) or "Player"

    @property
    def status_text(self):
        if self.email_failed:
            return "Email failed"
        return self.status.capitalize()

    @property
    def badge(self):
        if self.email_failed:
            return "declined"
        return {"invited": "pending", "joined": "approved"}.get(self.status, self.status)


def _offer_status(offer):
    if offer.status == Status.APPROVED:
        return "joined"
    if offer.status == Status.DECLINED:
        return "declined"
    if offer.status == Status.EXPIRED or offer.is_expired():
        return "expired"
    return "invited"


def _welcome_failures(club, users):
    """Map user id to the newest failed welcome message pk (or None) for users whose
    newest welcome message failed or bounced. One query."""
    from mail.models import EmailMessage

    newest = {}
    messages = (
        EmailMessage.objects.filter(
            kind=EmailMessage.Kind.WELCOME,
            user__in=users,
        )
        .filter(Q(club=club) | Q(club__isnull=True))
        .order_by("-created", "-pk")
        .values_list("pk", "user_id", "club_id", "status")
    )
    failed_states = (EmailMessage.Status.FAILED, EmailMessage.Status.BOUNCED)
    result = {}
    for pk, user_id, club_id, status in messages:
        if user_id not in newest:
            newest[user_id] = status in failed_states
            if newest[user_id]:
                result[user_id] = None
        if status in failed_states and club_id == club.pk and result.get(user_id, 0) is None:
            result[user_id] = pk
    return result


def invite_rows(club):
    """One row per invited email: offers to existing accounts and new-account entries."""
    rows = []
    seen = set()
    offers = (
        JoinRequest.objects.for_club(club)
        .filter(source=Source.EMAIL)
        .exclude(status=Status.WITHDRAWN)
        .select_related("user")
        .order_by("-created_at", "-pk")
    )
    for offer in offers:
        if offer.user_id in seen:
            continue
        seen.add(offer.user_id)
        status = _offer_status(offer)
        open_ = status in ("invited", "expired")
        rows.append(
            InviteRow(
                "offer",
                offer.pk,
                offer.user.email,
                offer.created_at,
                status,
                open_,
                open_,
                name=person_label(offer.user, True),
                is_club_admin=offer.is_club_admin,
                is_game_master=offer.is_game_master,
            )
        )
    offer_emails = {r.email.lower() for r in rows}
    entries = [
        e for e in WhitelistEntry.objects.for_club(club) if e.email.lower() not in offer_emails
    ]
    users = {
        u.email.lower(): u
        for u in User.objects.annotate(lowered=Lower("email")).filter(
            lowered__in=[e.email.lower() for e in entries]
        )
    }
    member_roles = {
        user_id: (is_admin, is_gm)
        for user_id, is_admin, is_gm in Membership.objects.current()
        .filter(club=club, user__in=users.values())
        .values_list("user_id", "is_club_admin", "is_game_master")
    }
    failed = _welcome_failures(club, [u for u in users.values() if u.last_login is None])
    for entry in entries:
        user = users.get(entry.email.lower())
        if user is None or user.pk not in member_roles:
            continue
        status = "invited" if user.last_login is None else "joined"
        open_ = status == "invited" and user.pk != club.owner_id
        is_admin, is_gm = member_roles[user.pk]
        row = InviteRow(
            "account",
            entry.pk,
            entry.email,
            entry.created,
            status,
            open_,
            open_,
            name=person_label(user, True),
            is_club_admin=is_admin,
            is_game_master=is_gm,
        )
        if status == "invited" and user.pk in failed:
            row.email_failed = True
            if user.must_change_password:
                row.show_link_pk = failed[user.pk]
        rows.append(row)
    rows.sort(key=lambda r: (-r.invited.timestamp(), r.email.lower()))
    return rows

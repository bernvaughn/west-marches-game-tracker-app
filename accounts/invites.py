"""Invite links, join requests and email offers to join a club."""

from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import ClubInviteLink, JoinRequest, Membership, User
from .passwords import get_or_create_member
from .plan_limits import require_room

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


def create_link(club, *, created_by, days=DEFAULT_LINK_DAYS, label=""):
    if not links_enabled():
        raise InviteError("Invite links are off in the demo.")
    if days not in LINK_DAYS:
        raise InviteError("Pick 1, 7 or 30 days.")
    return ClubInviteLink.objects.create(
        club=club,
        created_by=created_by,
        label=(label or "").strip(),
        expires_at=timezone.now() + timedelta(days=days),
    )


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
    with transaction.atomic():
        _expire_stale_offers(club, user)
        pending = JoinRequest.objects.filter(club=club, user=user, status=Status.PENDING).first()
        if pending is not None and pending.source == Source.LINK:
            if user.email_unconfirmed_since is not None:
                raise InviteError(
                    "That person asked to join and has not confirmed their email yet."
                )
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
    from player_characters.models import Character

    expired = False
    with transaction.atomic():
        locked = JoinRequest.objects.select_for_update().select_related("club").get(pk=offer.pk)
        if _check_offer(locked, user):
            membership, _ = get_or_create_member(
                locked.club,
                user.email,
                is_club_admin=locked.is_club_admin,
                is_game_master=locked.is_game_master,
            )
            if locked.character_name:
                require_room(locked.club, "characters")
                Character.objects.create(
                    club=locked.club,
                    owner=membership,
                    name=locked.character_name,
                    level=locked.club.starting_level
                    if locked.club.require_starting_level
                    else None,
                )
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


def pending_for_user(user):
    return JoinRequest.objects.filter(
        user=user,
        source=Source.EMAIL,
        status=Status.PENDING,
        expires_at__gt=timezone.now(),
        club__archived_at__isnull=True,
    ).select_related("club")

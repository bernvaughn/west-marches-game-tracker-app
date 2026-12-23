"""Club transfer: an owner offers a club to another owner, who accepts within a few days."""

from datetime import timedelta

from django.db import transaction
from django.dispatch import Signal
from django.utils import timezone

from config import plans

from .models import Club, ClubTransfer, Membership, User
from .plan_limits import can_own_another_club, plan_for_user, usage
from .starter_content import seed_pending_starters

transfer_offered = Signal()
transfer_decided = Signal()

RECEIVER_PLANS = (plans.PLUS, plans.MAX, plans.UNLIMITED)


class TransferError(Exception):
    def __init__(self, message, plans_link=False):
        self.message = message
        self.plans_link = plans_link
        super().__init__(message)


def _send(signal, transfer):
    transaction.on_commit(lambda: signal.send(sender=ClubTransfer, transfer=transfer))


def can_send(user, club):
    return bool(user.is_superuser or (club.owner_id is not None and club.owner_id == user.pk))


def pending_for_club(club):
    return ClubTransfer.objects.filter(
        club=club, status=ClubTransfer.Status.PENDING, expires_at__gte=timezone.now()
    ).first()


def over_limits(club, plan):
    """Plural labels of the club resources that exceed the plan's limits."""
    used = usage(club)
    limits = plans.LIMITS[plan]
    labels = []
    for resource in plans.CLUB_RESOURCES:
        limit = limits[resource]
        if limit is not None and used[resource] > limit:
            labels.append(plans.RESOURCE_LABELS[resource][1])
    return labels


def expire_stale(club=None):
    now = timezone.now()
    rows = ClubTransfer.objects.filter(status=ClubTransfer.Status.PENDING, expires_at__lt=now)
    if club is not None:
        rows = rows.filter(club=club)
    count = 0
    for transfer in list(rows):
        transfer.status = ClubTransfer.Status.EXPIRED
        transfer.decided_at = now
        transfer.save(update_fields=["status", "decided_at"])
        _send(transfer_decided, transfer)
        count += 1
    return count


UNCONFIRMED_OWNER_MESSAGE = (
    "This email address is not confirmed yet. Ask the person to confirm it first."
)


def _recent_accept(club_id):
    since = timezone.now() - timedelta(hours=plans.TRANSFER_MIN_HOURS)
    return ClubTransfer.objects.filter(
        club_id=club_id, status=ClubTransfer.Status.ACCEPTED, decided_at__gt=since
    ).exists()


def _check_receiver_plan(receiver):
    plan = plan_for_user(receiver)
    if plan not in RECEIVER_PLANS:
        raise TransferError(
            f"The {plans.PLAN_NAMES[plan]} plan cannot own a transferred club. "
            "The new owner needs the Plus plan or above.",
            plans_link=True,
        )


def offer(club, to_email, by):
    from sandbox.models import DemoSandbox

    if not can_send(by, club):
        raise TransferError("Only the club owner or a site admin can offer this club.")
    if club.owner_id is None:
        raise TransferError("This club has no owner yet.")
    if club.is_archived:
        raise TransferError("An archived club cannot be transferred. Restore it first.")
    if DemoSandbox.objects.filter(club=club).exists():
        raise TransferError("A demo sandbox club cannot be transferred.")
    receiver = User.objects.filter(email__iexact=(to_email or "").strip(), is_active=True).first()
    if receiver is None:
        raise TransferError("No account has that email address.")
    if receiver.email_unconfirmed_since is not None:
        raise TransferError(UNCONFIRMED_OWNER_MESSAGE)
    if receiver.pk == club.owner_id:
        raise TransferError("That account already owns this club.")
    _check_receiver_plan(receiver)
    expire_stale(club)
    if pending_for_club(club) is not None:
        raise TransferError("This club already has a pending offer. Cancel it first.")
    if _recent_accept(club.pk):
        raise TransferError(
            f"This club moved in the last {plans.TRANSFER_MIN_HOURS} hours. Try again later."
        )
    with transaction.atomic():
        transfer = ClubTransfer.objects.create(
            club=club,
            club_name=club.name,
            club_slug=club.slug,
            from_owner=club.owner,
            to_owner=receiver,
            created_by=by,
        )
        _send(transfer_offered, transfer)
    return transfer


def _expire_one(transfer):
    transfer.status = ClubTransfer.Status.EXPIRED
    transfer.decided_at = timezone.now()
    transfer.save(update_fields=["status", "decided_at"])
    _send(transfer_decided, transfer)


def accept(transfer, by):
    expired = False
    with transaction.atomic():
        transfer = ClubTransfer.objects.select_for_update().get(pk=transfer.pk)
        club = (
            Club.objects.select_for_update().filter(pk=transfer.club_id).first()
            if transfer.club_id
            else None
        )
        if by.pk != transfer.to_owner_id:
            raise TransferError("Only the person who received this offer can accept it.")
        if transfer.status != ClubTransfer.Status.PENDING:
            raise TransferError("This offer is no longer open.")
        if timezone.now() > transfer.expires_at:
            _expire_one(transfer)
            expired = True
        else:
            if club is None:
                raise TransferError("This club no longer exists.")
            if club.is_archived:
                raise TransferError("An archived club cannot be transferred.")
            if club.owner_id != transfer.from_owner_id:
                raise TransferError("The club owner changed after this offer. Ask for a new one.")
            receiver = transfer.to_owner
            if receiver.email_unconfirmed_since is not None:
                raise TransferError(UNCONFIRMED_OWNER_MESSAGE)
            _check_receiver_plan(receiver)
            if _recent_accept(club.pk):
                raise TransferError(
                    f"This club moved in the last {plans.TRANSFER_MIN_HOURS} hours. "
                    "Try again later."
                )
            check = can_own_another_club(receiver)
            if not check.ok:
                raise TransferError(check.message, plans_link=True)
            club.owner = receiver
            club.save(update_fields=["owner"])
            seed_pending_starters(club)
            membership, _ = Membership.objects.get_or_create(user=receiver, club=club)
            if membership.deactivated_at is not None:
                membership.reactivate()
            if not membership.is_club_admin:
                membership.is_club_admin = True
                membership.save(update_fields=["is_club_admin"])
            transfer.status = ClubTransfer.Status.ACCEPTED
            transfer.decided_at = timezone.now()
            transfer.save(update_fields=["status", "decided_at"])
            _send(transfer_decided, transfer)
    if expired:
        raise TransferError("This offer expired. Ask for a new one.")
    return transfer


def _decide(transfer, status):
    with transaction.atomic():
        transfer = ClubTransfer.objects.select_for_update().get(pk=transfer.pk)
        if transfer.status != ClubTransfer.Status.PENDING:
            raise TransferError("This offer is no longer open.")
        transfer.status = status
        transfer.decided_at = timezone.now()
        transfer.save(update_fields=["status", "decided_at"])
        _send(transfer_decided, transfer)
    return transfer


def decline(transfer, by):
    if by.pk != transfer.to_owner_id:
        raise TransferError("Only the person who received this offer can decline it.")
    return _decide(transfer, ClubTransfer.Status.DECLINED)


def cancel(transfer, by):
    allowed = {transfer.from_owner_id, transfer.created_by_id}
    if transfer.club_id and transfer.club.owner_id:
        allowed.add(transfer.club.owner_id)
    if not (by.is_superuser or by.pk in allowed):
        raise TransferError("Only the sender or a site admin can cancel this offer.")
    return _decide(transfer, ClubTransfer.Status.CANCELLED)

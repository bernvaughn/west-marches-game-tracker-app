from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts import transfers
from accounts.models import Club, ClubTransfer, Membership, User
from accounts.plan_limits import can_add
from config import plans
from sandbox.models import DemoSandbox

pytestmark = [pytest.mark.django_db, pytest.mark.story("U388")]


def mk(email, plan=plans.PLUS, **kw):
    return User.objects.create_user(email, password="pw", display_name=email[:3], plan=plan, **kw)


@pytest.fixture
def owner():
    return mk("owner@example.com", plans.FREE)


@pytest.fixture
def tclub(owner):
    c = Club.objects.create(name="Ash Club", slug="ash", owner=owner)
    Membership.objects.create(user=owner, club=c, is_club_admin=True)
    return c


@pytest.fixture
def receiver():
    return mk("recv@example.com")


def test_free_receiver_refused(tclub, owner):
    mk("free@example.com", plans.FREE)
    with pytest.raises(transfers.TransferError):
        transfers.offer(tclub, "free@example.com", owner)


def test_plus_receiver_allowed_and_free_sender(tclub, owner, receiver):
    t = transfers.offer(tclub, "RECV@example.com", owner)
    assert t.status == "pending"
    assert t.expires_at == t.created_at + timedelta(days=7)


def test_site_admin_and_club_admin(tclub, receiver, site_admin, client):
    transfers.offer(tclub, receiver.email, site_admin)
    ca = mk("ca@example.com")
    Membership.objects.create(user=ca, club=tclub, is_club_admin=True)
    with pytest.raises(transfers.TransferError):
        transfers.offer(tclub, receiver.email, ca)
    client.force_login(ca)
    assert client.get(reverse("accounts:club_transfer", args=["ash"])).status_code == 403


def test_accept_day_seven_and_after(tclub, owner, receiver):
    t = transfers.offer(tclub, receiver.email, owner)
    ClubTransfer.objects.filter(pk=t.pk).update(expires_at=timezone.now() + timedelta(seconds=5))
    transfers.accept(t, receiver)
    tclub.refresh_from_db()
    assert tclub.owner == receiver


def test_accept_after_expiry_refused(tclub, owner, receiver):
    t = transfers.offer(tclub, receiver.email, owner)
    ClubTransfer.objects.filter(pk=t.pk).update(expires_at=timezone.now() - timedelta(seconds=1))
    with pytest.raises(transfers.TransferError):
        transfers.accept(t, receiver)
    t.refresh_from_db()
    assert t.status == "expired"
    tclub.refresh_from_db()
    assert tclub.owner == owner


def test_second_pending_refused(tclub, owner, receiver):
    transfers.offer(tclub, receiver.email, owner)
    with pytest.raises(transfers.TransferError):
        transfers.offer(tclub, receiver.email, owner)


def test_24_hour_gap(tclub, owner, receiver):
    t = transfers.offer(tclub, receiver.email, owner)
    transfers.accept(t, receiver)
    tclub.refresh_from_db()
    third = mk("third@example.com")
    with pytest.raises(transfers.TransferError):
        transfers.offer(tclub, third.email, receiver)
    ClubTransfer.objects.filter(pk=t.pk).update(decided_at=timezone.now() - timedelta(hours=25))
    transfers.offer(tclub, third.email, receiver)


@pytest.mark.story("U378")
def test_club_limit_checked_at_accept(tclub, owner, receiver):
    t = transfers.offer(tclub, receiver.email, owner)
    for i in range(plans.LIMITS[plans.PLUS]["clubs"]):
        Club.objects.create(name=f"X{i}", slug=f"x{i}", owner=receiver)
    with pytest.raises(transfers.TransferError) as e:
        transfers.accept(t, receiver)
    assert e.value.plans_link
    tclub.refresh_from_db()
    assert tclub.owner == owner


@pytest.mark.story("U378")
def test_downgraded_receiver_refused(tclub, owner, receiver):
    t = transfers.offer(tclub, receiver.email, owner)
    User.objects.filter(pk=receiver.pk).update(plan=plans.FREE)
    receiver.refresh_from_db()
    with pytest.raises(transfers.TransferError):
        transfers.accept(t, receiver)


def test_oversized_club_comes_across_whole(tclub, owner, receiver):
    limit = plans.LIMITS[plans.PLUS]["players"]
    for i in range(limit + 1):
        Membership.objects.create(user=mk(f"p{i}@example.com", plans.FREE), club=tclub)
    before = Membership.objects.filter(club=tclub).count()
    t = transfers.offer(tclub, receiver.email, owner)
    assert transfers.over_limits(tclub, plans.PLUS) == ["players"]
    transfers.accept(t, receiver)
    tclub.refresh_from_db()
    assert tclub.owner == receiver
    assert Membership.objects.filter(club=tclub).count() == before + 1
    assert not can_add(tclub, "players").ok


def test_archived_and_sandbox_refused(tclub, owner, receiver):
    tclub.archived_at = timezone.now()
    tclub.save()
    with pytest.raises(transfers.TransferError):
        transfers.offer(tclub, receiver.email, owner)
    tclub.archived_at = None
    tclub.save()
    DemoSandbox.objects.create(slot=1, club=tclub, visitor=mk("v@example.com"))
    with pytest.raises(transfers.TransferError):
        transfers.offer(tclub, receiver.email, owner)


def test_accept_roles_decline_cancel(tclub, owner, receiver):
    t = transfers.offer(tclub, receiver.email, owner)
    transfers.accept(t, receiver)
    assert Membership.objects.get(user=receiver, club=tclub).is_club_admin
    assert Membership.objects.filter(user=owner, club=tclub).exists()


def test_decline_and_cancel_keep_owner(tclub, owner, receiver):
    t = transfers.offer(tclub, receiver.email, owner)
    transfers.decline(t, receiver)
    t = transfers.offer(tclub, receiver.email, owner)
    transfers.cancel(t, owner)
    tclub.refresh_from_db()
    assert tclub.owner == owner
    assert list(ClubTransfer.objects.values_list("status", flat=True).order_by("pk")) == [
        "declined",
        "cancelled",
    ]


def test_signals(tclub, owner, receiver, django_capture_on_commit_callbacks):
    seen = []

    def on_offer(sender, transfer, **kw):
        seen.append(("offered", transfer.pk))

    def on_decide(sender, transfer, **kw):
        seen.append(("decided", transfer.status))

    transfers.transfer_offered.connect(on_offer)
    transfers.transfer_decided.connect(on_decide)
    try:
        with django_capture_on_commit_callbacks(execute=True):
            t = transfers.offer(tclub, receiver.email, owner)
        with django_capture_on_commit_callbacks(execute=True):
            transfers.accept(t, receiver)
    finally:
        transfers.transfer_offered.disconnect(on_offer)
        transfers.transfer_decided.disconnect(on_decide)
    assert seen == [("offered", t.pk), ("decided", "accepted")]


def test_views(tclub, owner, receiver, login, other_player):
    c = login(owner)
    url = reverse("accounts:club_transfer", args=["ash"])
    assert "fits the Free plan" in c.get(url).content.decode()
    assert (
        "Transfer this club"
        in c.get(reverse("accounts:club_settings", args=["ash"])).content.decode()
    )
    r = c.post(url, {"email": receiver.email})
    assert r.status_code == 302
    assert "Waiting for recv@example.com" in c.get(url).content.decode()
    assert "Accept" in login(receiver).get(reverse("home")).content.decode()
    assert "Accept" not in login(other_player).get(reverse("home")).content.decode()
    t = ClubTransfer.objects.get()
    assert login(other_player).post(reverse("transfer_accept", args=[t.pk])).status_code == 404
    login(receiver).post(reverse("transfer_accept", args=[t.pk]))
    tclub.refresh_from_db()
    assert tclub.owner == receiver


def _unconfirm(user):
    user.email_unconfirmed_since = timezone.now()
    user.save(update_fields=["email_unconfirmed_since"])


@pytest.mark.story("U1018")
def test_offer_to_unconfirmed_refused(tclub, owner, receiver):
    _unconfirm(receiver)
    with pytest.raises(transfers.TransferError, match="not confirmed yet"):
        transfers.offer(tclub, receiver.email, owner)
    assert ClubTransfer.objects.count() == 0


@pytest.mark.story("U1018")
def test_accept_by_unconfirmed_refused(tclub, owner, receiver):
    t = transfers.offer(tclub, receiver.email, owner)
    _unconfirm(receiver)
    with pytest.raises(transfers.TransferError, match="not confirmed yet"):
        transfers.accept(t, receiver)
    t.refresh_from_db()
    tclub.refresh_from_db()
    assert t.status == ClubTransfer.Status.PENDING
    assert tclub.owner_id == owner.pk


@pytest.mark.story("U1018")
def test_offer_view_unconfirmed_message(tclub, owner, receiver, login):
    _unconfirm(receiver)
    r = login(owner).post(
        reverse("accounts:club_transfer", args=["ash"]), {"email": receiver.email}
    )
    assert "not confirmed yet" in r.content.decode()
    assert ClubTransfer.objects.count() == 0

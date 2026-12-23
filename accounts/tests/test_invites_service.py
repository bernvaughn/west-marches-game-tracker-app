from datetime import timedelta

import pytest
from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils import timezone

from accounts import invites
from accounts.invites import InviteError
from accounts.models import ClubInviteLink, JoinRequest, Membership, User
from accounts.plan_limits import LimitReached
from downtime.models import DowntimePointEntry
from player_characters.models import Character

pytestmark = pytest.mark.django_db


def make_user(email="joiner@example.com"):
    return User.objects.create_user(email, password="pw")


def make_link(club, admin, **kw):
    return invites.create_link(club, created_by=admin, **kw)


def free_club(club):
    owner = User.objects.create_user("owner@example.com", password="pw", plan="free")
    club.owner = owner
    club.save()
    return club


def fill_members(club, total):
    n = Membership.objects.filter(club=club).count()
    for i in range(n, total):
        u = User.objects.create_user(f"fill{i}@example.com", password="pw")
        Membership.objects.create(user=u, club=club)


# --- links (U555) ---


@pytest.mark.story("U555")
def test_create_link_makes_long_unique_tokens(club, club_admin):
    a = make_link(club, club_admin)
    b = make_link(club, club_admin, label="  Flyer  ")
    assert a.token != b.token
    assert len(a.token) >= 30
    assert b.label == "Flyer"
    assert a.expires_at > timezone.now() + timedelta(days=6)


@pytest.mark.story("U555")
@pytest.mark.parametrize("days", [1, 7, 30])
def test_allowed_days(club, club_admin, days):
    link = make_link(club, club_admin, days=days)
    assert link.expires_at <= timezone.now() + timedelta(days=days)


@pytest.mark.story("U555")
def test_other_days_refused(club, club_admin):
    with pytest.raises(InviteError):
        make_link(club, club_admin, days=5)


@pytest.mark.story("U555")
def test_create_link_refused_in_demo_mode(club, club_admin, settings):
    settings.DEMO_MODE = True
    with pytest.raises(InviteError):
        make_link(club, club_admin)


@pytest.mark.story("U555")
def test_live_link_cases(club, club_admin, settings):
    link = make_link(club, club_admin)
    assert invites.live_link(link.token) == link
    assert invites.live_link("nope") is None
    settings.DEMO_MODE = True
    assert invites.live_link(link.token) is None


@pytest.mark.story("U555")
def test_live_link_none_when_expired(club, club_admin):
    link = make_link(club, club_admin)
    ClubInviteLink.objects.filter(pk=link.pk).update(expires_at=timezone.now() - timedelta(1))
    assert invites.live_link(link.token) is None


@pytest.mark.story("U555")
def test_disable_link_once(club, club_admin):
    link = make_link(club, club_admin)
    invites.disable_link(link)
    first = link.disabled_at
    invites.disable_link(link)
    assert link.disabled_at == first
    assert invites.live_link(link.token) is None


@pytest.mark.story("U555")
def test_live_link_none_for_archived_club(club, club_admin):
    link = make_link(club, club_admin)
    club.archived_at = timezone.now()
    club.save()
    assert invites.live_link(link.token) is None


@pytest.mark.story("U555")
def test_links_are_club_scoped(club, other_club, club_admin):
    link = make_link(club, club_admin)
    assert link in ClubInviteLink.objects.for_club(club)
    assert not ClubInviteLink.objects.for_club(other_club).exists()


# --- request to join (U556) ---


@pytest.mark.story("U556")
def test_request_to_join_is_idempotent(club, club_admin):
    link = make_link(club, club_admin)
    user = make_user()
    first = invites.request_to_join(link, user)
    assert first.status == "pending" and first.source == "link" and first.link == link
    assert invites.request_to_join(link, user) == first
    assert JoinRequest.objects.count() == 1


@pytest.mark.story("U556")
def test_second_pending_row_violates_constraint(club, club_admin):
    user = make_user()
    JoinRequest.objects.create(club=club, user=user)
    with pytest.raises(IntegrityError), transaction.atomic():
        JoinRequest.objects.create(club=club, user=user)


@pytest.mark.story("U556")
def test_member_cannot_request(club, club_admin, player):
    link = make_link(club, club_admin)
    with pytest.raises(InviteError):
        invites.request_to_join(link, player)


@pytest.mark.story("U556")
def test_dead_link_refused(club, club_admin):
    link = make_link(club, club_admin)
    invites.disable_link(link)
    with pytest.raises(InviteError, match="no longer works"):
        invites.request_to_join(link, make_user())


@pytest.mark.story("U556")
def test_request_refused_with_live_offer(club, club_admin):
    user = make_user()
    invites.offer_by_email(club, user.email, created_by=club_admin)
    link = make_link(club, club_admin)
    with pytest.raises(InviteError):
        invites.request_to_join(link, user)


@pytest.mark.story("U556")
def test_decline_then_new_request(club, club_admin):
    link = make_link(club, club_admin)
    user = make_user()
    first = invites.request_to_join(link, user)
    invites.decline(first, by=club_admin)
    second = invites.request_to_join(link, user)
    assert second.pk != first.pk and second.status == "pending"


# --- approve and decline (U557) ---


@pytest.mark.story("U557")
def test_approve_adds_member(club, club_admin):
    link = make_link(club, club_admin)
    user = make_user()
    jr = invites.request_to_join(link, user)
    jr.is_game_master = True
    jr.save()
    m = invites.approve(jr, by=club_admin)
    assert m.user == user and m.is_game_master and not m.is_club_admin
    jr.refresh_from_db()
    assert jr.status == "approved" and jr.decided_by == club_admin and jr.decided_at
    with pytest.raises(InviteError):
        invites.approve(jr, by=club_admin)


@pytest.mark.story("U557")
def test_approve_reactivates_member(club, club_admin):
    user = make_user()
    m = Membership.objects.create(user=user, club=club, deactivated_at=timezone.now())
    link = make_link(club, club_admin)
    jr = invites.request_to_join(link, user)
    invites.approve(jr, by=club_admin)
    m.refresh_from_db()
    assert m.deactivated_at is None


@pytest.mark.story("U557")
def test_approve_over_player_limit(club, club_admin):
    free_club(club)
    fill_members(club, 10)
    jr = invites.request_to_join(make_link(club, club_admin), make_user())
    with pytest.raises(LimitReached):
        invites.approve(jr, by=club_admin)
    jr.refresh_from_db()
    assert jr.status == "pending"
    assert not Membership.objects.filter(club=club, user=jr.user).exists()


@pytest.mark.story("U557")
def test_decline_only_pending_link_requests(club, club_admin):
    jr = invites.request_to_join(make_link(club, club_admin), make_user())
    invites.decline(jr, by=club_admin)
    assert jr.status == "declined"
    with pytest.raises(InviteError):
        invites.decline(jr, by=club_admin)


@pytest.mark.story("U557")
def test_pending_for_club_scoped_and_link_only(club, other_club, club_admin):
    jr = invites.request_to_join(make_link(club, club_admin), make_user())
    invites.offer_by_email(club, make_user("o@example.com").email, created_by=club_admin)
    JoinRequest.objects.create(club=other_club, user=make_user("x@example.com"))
    assert list(invites.pending_for_club(club)) == [jr]
    assert list(invites.pending_for_club(other_club)) != [jr]


# --- email offers (U558) ---


@pytest.mark.story("U558")
def test_offer_needs_existing_account(club, club_admin):
    with pytest.raises(InviteError):
        invites.offer_by_email(club, "nobody@example.com", created_by=club_admin)


@pytest.mark.story("U558")
def test_offer_refused_for_member_and_pending_request(club, club_admin, player):
    with pytest.raises(InviteError):
        invites.offer_by_email(club, player.email, created_by=club_admin)
    user = make_user()
    invites.request_to_join(make_link(club, club_admin), user)
    with pytest.raises(InviteError):
        invites.offer_by_email(club, user.email, created_by=club_admin)


@pytest.mark.story("U558")
def test_offer_expires_in_14_days_and_updates(club, club_admin):
    user = make_user()
    offer = invites.offer_by_email(club, user.email, created_by=club_admin)
    assert timedelta(days=13) < offer.expires_at - timezone.now() <= timedelta(days=14)
    again = invites.offer_by_email(
        club, user.email, created_by=club_admin, is_game_master=True, character_name="Bo"
    )
    assert again.pk == offer.pk and again.is_game_master and again.character_name == "Bo"


@pytest.mark.story("U558")
def test_offer_checks_player_limit(club, club_admin):
    free_club(club)
    fill_members(club, 10)
    with pytest.raises(LimitReached):
        invites.offer_by_email(club, make_user().email, created_by=club_admin)


@pytest.mark.story("U558")
def test_accept_offer_makes_member_and_character(club, club_admin):
    user = make_user()
    offer = invites.offer_by_email(
        club, user.email, created_by=club_admin, is_club_admin=True, character_name="Hero"
    )
    m = invites.accept_offer(offer, user)
    assert m.is_club_admin
    assert Character.objects.filter(club=club, owner=m, name="Hero").exists()
    offer.refresh_from_db()
    assert offer.status == "approved" and offer.decided_by == user


@pytest.mark.story("U919")
def test_accept_offer_gives_the_character_starting_points(club, club_admin):
    user = make_user()
    offer = invites.offer_by_email(club, user.email, created_by=club_admin, character_name="Hero")
    invites.accept_offer(offer, user)
    entry = DowntimePointEntry.objects.get(character__name="Hero", character__club=club)
    assert entry.delta == 2 and entry.created_by == user


@pytest.mark.story("U558")
def test_accept_checks_player_limit(club, club_admin):
    free_club(club)
    user = make_user()
    offer = invites.offer_by_email(club, user.email, created_by=club_admin)
    fill_members(club, 10)
    with pytest.raises(LimitReached):
        invites.accept_offer(offer, user)
    offer.refresh_from_db()
    assert offer.status == "pending"


@pytest.mark.story("U558")
def test_accept_character_limit_rolls_back(club, club_admin):
    free_club(club)
    owner = Membership.objects.create(user=make_user("c@example.com"), club=club)
    for i in range(15):
        Character.objects.create(club=club, owner=owner, name=f"c{i}")
    user = make_user()
    offer = invites.offer_by_email(club, user.email, created_by=club_admin, character_name="Hero")
    with pytest.raises(LimitReached):
        invites.accept_offer(offer, user)
    assert not Membership.objects.filter(club=club, user=user).exists()
    offer.refresh_from_db()
    assert offer.status == "pending"


@pytest.mark.story("U558")
def test_expired_offer_cannot_be_accepted_or_declined(club, club_admin):
    user = make_user()
    offer = invites.offer_by_email(club, user.email, created_by=club_admin)
    JoinRequest.objects.filter(pk=offer.pk).update(expires_at=timezone.now() - timedelta(1))
    with pytest.raises(InviteError, match="expired"):
        invites.accept_offer(offer, user)
    offer.refresh_from_db()
    assert offer.status == "expired"
    assert not Membership.objects.filter(club=club, user=user).exists()
    other = invites.offer_by_email(club, user.email, created_by=club_admin)
    JoinRequest.objects.filter(pk=other.pk).update(expires_at=timezone.now() - timedelta(1))
    with pytest.raises(InviteError, match="expired"):
        invites.decline_offer(other, user)


@pytest.mark.story("U558")
def test_other_user_cannot_answer_offer(club, club_admin, player):
    user = make_user()
    offer = invites.offer_by_email(club, user.email, created_by=club_admin)
    with pytest.raises(InviteError):
        invites.accept_offer(offer, player)
    with pytest.raises(InviteError):
        invites.decline_offer(offer, player)


@pytest.mark.story("U558")
def test_decline_offer_and_pending_for_user(club, other_club, club_admin):
    user = make_user()
    a = invites.offer_by_email(club, user.email, created_by=club_admin)
    b = invites.offer_by_email(other_club, user.email, created_by=club_admin)
    assert set(invites.pending_for_user(user)) == {a, b}
    invites.decline_offer(a, user)
    JoinRequest.objects.filter(pk=b.pk).update(expires_at=timezone.now() - timedelta(1))
    assert list(invites.pending_for_user(user)) == []
    assert a.status == "declined"


# --- URLs (U555) ---


@pytest.mark.story("U555")
def test_stub_urls_resolve_and_404(club, club_admin_client):
    kw = {"club_slug": club.slug}
    names = [
        ("invites:requests", kw),
        ("invites:approve", {**kw, "pk": 1}),
        ("invites:decline", {**kw, "pk": 1}),
        ("join", {"token": "abc"}),
        ("join_new_account", {"token": "abc"}),
        ("offer_accept", {"pk": 1}),
        ("offer_decline", {"pk": 1}),
    ]
    for name, args in names:
        if name in {"offer_decline", "invites:approve", "invites:decline"}:
            # Story U558: offer_decline is real now, but POST only.
            assert club_admin_client.get(reverse(name, kwargs=args)).status_code == 405, name
        elif name == "invites:requests":
            # Story U557: the join queue page is real now.
            assert club_admin_client.get(reverse(name, kwargs=args)).status_code == 200, name
        else:
            assert club_admin_client.get(reverse(name, kwargs=args)).status_code == 404, name


# --- confirmed email for offers (U950) ---

D10 = "has not confirmed their email yet"


def _unconfirm(user):
    user.email_unconfirmed_since = timezone.now()
    user.save(update_fields=["email_unconfirmed_since"])


@pytest.mark.story("U950")
def test_offer_refused_for_unconfirmed_account(club, club_admin):
    user = make_user()
    _unconfirm(user)
    with pytest.raises(InviteError, match=D10):
        invites.offer_by_email(club, user.email, created_by=club_admin, is_club_admin=True)
    assert not JoinRequest.objects.filter(club=club, user=user).exists()


@pytest.mark.story("U950")
def test_offer_refresh_refused_once_unconfirmed(club, club_admin):
    user = make_user()
    invites.offer_by_email(club, user.email, created_by=club_admin)
    _unconfirm(user)
    user.refresh_from_db()
    with pytest.raises(InviteError, match=D10):
        invites.offer_by_email(club, user.email, created_by=club_admin, is_club_admin=True)
    assert not JoinRequest.objects.get(club=club, user=user).is_club_admin


@pytest.mark.story("U950")
def test_accept_refused_while_unconfirmed_even_with_stale_user(club, club_admin):
    user = make_user()
    offer = invites.offer_by_email(club, user.email, created_by=club_admin, is_club_admin=True)
    stale = User.objects.get(pk=user.pk)
    _unconfirm(user)
    with pytest.raises(InviteError, match="Confirm your email first"):
        invites.accept_offer(offer, stale)
    assert not Membership.objects.filter(club=club, user=user).exists()
    offer.refresh_from_db()
    assert offer.status == JoinRequest.Status.PENDING


@pytest.mark.story("U950")
def test_confirmed_account_offer_and_accept_work(club, club_admin):
    user = make_user()
    offer = invites.offer_by_email(club, user.email, created_by=club_admin)
    invites.accept_offer(offer, user)
    assert Membership.objects.filter(club=club, user=user).exists()
    with pytest.raises(InviteError, match="No account uses that email."):
        invites.offer_by_email(club, "nobody@example.com", created_by=club_admin)


# --- automatic approval (U926) ---


def _auto_request(club, admin, **kw):
    link = make_link(club, admin, auto_approve=True)
    user = make_user()
    invites.request_to_join(link, user)
    return link, user


@pytest.mark.story("U926")
def test_auto_approve_makes_a_player(club, club_admin):
    _, user = _auto_request(club, club_admin)
    jr = invites.auto_approve(user, club)
    assert jr.status == JoinRequest.Status.APPROVED
    assert jr.decided_by is None
    member = Membership.objects.get(club=club, user=user)
    assert not member.is_game_master
    assert not member.is_club_admin
    assert invites.auto_approve(user, club) is None


@pytest.mark.story("U926")
def test_auto_approve_leaves_plain_off_and_expired_links_pending(club, club_admin):
    cases = []
    plain = make_link(club, club_admin)
    off = make_link(club, club_admin, auto_approve=True)
    expired = make_link(club, club_admin, auto_approve=True)
    for i, link in enumerate((plain, off, expired)):
        user = make_user(f"u{i}@example.com")
        invites.request_to_join(link, user)
        cases.append(user)
    invites.disable_link(off)
    expired.expires_at = timezone.now() - timedelta(days=1)
    expired.save()
    for user in cases:
        assert invites.auto_approve(user, club) is None
        assert JoinRequest.objects.get(user=user).status == JoinRequest.Status.PENDING
        assert not Membership.objects.filter(club=club, user=user).exists()


@pytest.mark.story("U926")
def test_auto_approve_keeps_request_pending_when_plan_full(club, club_admin):
    free_club(club)
    _, user = _auto_request(club, club_admin)
    fill_members(club, 20)
    assert invites.auto_approve(user, club) is None
    assert JoinRequest.objects.get(user=user).status == JoinRequest.Status.PENDING


@pytest.mark.story("U926")
def test_auto_approve_needs_confirmed_email(club, club_admin):
    _, user = _auto_request(club, club_admin)
    user.email_unconfirmed_since = timezone.now()
    user.save()
    assert invites.auto_approve(user, club) is None
    assert not Membership.objects.filter(club=club, user=user).exists()

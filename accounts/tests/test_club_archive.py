from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, Membership, User
from accounts.plan_limits import owned_club_count
from config.plans import ARCHIVE_DAYS

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner(club):
    user = User.objects.create_user("owner@example.com", password="pw", display_name="Owner")
    Membership.objects.create(user=user, club=club, is_club_admin=True)
    club.owner = user
    club.save(update_fields=["owner"])
    return user


def archive_url(club):
    return reverse("accounts:club_archive", args=[club.slug])


def restore_url(club):
    return reverse("accounts:club_restore", args=[club.slug])


def archived(club, days_ago=0):
    club.archived_at = timezone.now() - timedelta(days=days_ago)
    club.save(update_fields=["archived_at"])
    return club


@pytest.mark.story("U385")
def test_danger_zone_card_only_for_owner_and_site_admin(login, club, owner, club_admin, site_admin):
    url = reverse("accounts:club_settings", args=[club.slug])
    assert "Danger zone" in login(owner).get(url).content.decode()
    assert "Danger zone" in login(site_admin).get(url).content.decode()
    assert "Danger zone" not in login(club_admin).get(url).content.decode()


@pytest.mark.story("U385")
def test_confirm_page_text(login, club, owner):
    body = login(owner).get(archive_url(club)).content.decode()
    delete_date = timezone.now() + timedelta(days=ARCHIVE_DAYS)
    assert delete_date.strftime("%Y") in body
    assert "no early delete" in body.lower()
    assert "Backups still hold the data" in body


@pytest.mark.story("U385")
@pytest.mark.parametrize("who", ["owner", "site_admin"])
def test_owner_and_site_admin_archive(login, club, owner, site_admin, who):
    user = {"owner": owner, "site_admin": site_admin}[who]
    assert login(user).post(archive_url(club)).status_code == 302
    club.refresh_from_db()
    assert club.is_archived


@pytest.mark.story("U385")
def test_others_cannot_archive(login, club, owner, club_admin, player):
    for user in (club_admin, player):
        assert login(user).post(archive_url(club)).status_code == 403
    club.refresh_from_db()
    assert not club.is_archived


@pytest.mark.story("U385")
def test_archive_twice_keeps_first_date(login, club, owner):
    Club.objects.filter(pk=club.pk).update(archived_at=timezone.now())
    club.refresh_from_db()
    first = club.archived_at
    login(owner).post(archive_url(club))
    club.refresh_from_db()
    assert club.archived_at == first


@pytest.mark.story("U386")
def test_archived_notice_for_member_owner_and_outsider(login, club, owner, player, other_player):
    archived(club)
    delete_year = club.delete_on.strftime("%Y")
    for url in (
        reverse("club_home", args=[club.slug]),
        reverse("accounts:index", args=[club.slug]),
    ):
        r = login(player).get(url)
        assert r.status_code == 410
        body = r.content.decode()
        assert "This club is archived." in body and delete_year in body
        assert "Restore" not in body
        r = login(owner).get(url)
        assert r.status_code == 410 and "Restore this club" in r.content.decode()
    outsider = User.objects.create_user("out@example.com", password="pw")
    assert login(outsider).get(reverse("club_home", args=[club.slug])).status_code == 404


@pytest.mark.story("U385")
def test_restore_rules(login, club, owner, club_admin, site_admin):
    archived(club)
    assert login(club_admin).post(restore_url(club)).status_code == 403
    assert login(owner).get(restore_url(club)).status_code == 405
    club.refresh_from_db()
    assert club.is_archived
    assert login(owner).post(restore_url(club)).status_code == 302
    club.refresh_from_db()
    assert not club.is_archived
    archived(club)
    login(site_admin).post(restore_url(club))
    club.refresh_from_db()
    assert not club.is_archived


@pytest.mark.story("U385")
def test_restore_refused_after_window(login, club, owner):
    archived(club, days_ago=ARCHIVE_DAYS + 1)
    r = login(owner).post(restore_url(club))
    assert r.status_code == 302
    club.refresh_from_db()
    assert club.is_archived
    assert (
        "Restore this club"
        not in login(owner).get(reverse("club_home", args=[club.slug])).content.decode()
    )


@pytest.mark.story("U386")
def test_archived_clubs_leave_lists_and_owner_sees_section(
    login, club, owner, player, site_admin, other_club
):
    archived(club)
    for user in (player, site_admin):
        r = login(user).get(reverse("home"))
        assert club not in list(r.context["user_clubs"])
        assert "Club A" not in r.content.decode().split("Archived clubs")[0]
    body = login(owner).get(reverse("home")).content.decode()
    assert "Archived clubs" in body and "Club A" in body and "Restore" in body
    assert "Archived clubs" not in login(player).get(reverse("home")).content.decode()


@pytest.mark.story("U385")
def test_archived_club_still_counts_for_owner(club, owner):
    before = owned_club_count(owner)
    archived(club)
    assert owned_club_count(owner) == before == 1


@pytest.mark.story("U385")
def test_session_reminders_skip_archived_club():
    from mail.models import EmailMessage
    from mail.reminders import send_reminders
    from mail.tests.test_reminders import _enable_reminder, _make_club_and_members, _make_session

    data = _make_club_and_members("arch")
    _make_session(data["club"], data["admin_membership"], days_from_now=3)
    _enable_reminder(data["member1_membership"])
    archived(data["club"])
    send_reminders()
    assert not EmailMessage.objects.filter(kind=EmailMessage.Kind.REMINDER).exists()

from datetime import UTC, date, datetime

import pytest
from django.urls import reverse

from accounts import invites
from accounts.models import ClubInviteLink, JoinRequest, User
from accounts.templatetags.club_time import club_date

pytestmark = [pytest.mark.django_db, pytest.mark.story("U933")]

# 01:40 UTC is 8:40 pm the day before in US Eastern (winter).
LATE = datetime(2026, 12, 23, 1, 40, tzinfo=UTC)
FUTURE = datetime(2099, 12, 23, 1, 40, tzinfo=UTC)


@pytest.fixture
def eastern(club):
    club.timezone = "America/New_York"
    club.save()
    return club


@pytest.fixture
def other_user():
    return User.objects.create_user("other@example.com", password="pw", display_name="Other")


def test_filter_uses_club_day(eastern):
    assert club_date(LATE, eastern) == date(2026, 12, 22)
    assert club_date(None, eastern) == ""
    assert club_date("", eastern) == ""


def test_home_waiting_line(eastern, other_user, login):
    jr = JoinRequest.objects.create(
        club=eastern, user=other_user, source=JoinRequest.Source.LINK, created_by=other_user
    )
    JoinRequest.objects.filter(pk=jr.pk).update(created_at=LATE)
    html = login(other_user).get(reverse("home")).content.decode()
    assert "asked 22 Dec 2026" in html


def test_home_and_offer_answer_by(eastern, club_admin, other_user, login):
    offer = invites.offer_by_email(eastern, other_user.email, created_by=club_admin)
    type(offer).objects.filter(pk=offer.pk).update(expires_at=FUTURE)
    client = login(other_user)
    assert "Answer by 22 Dec 2099" in client.get(reverse("home")).content.decode()
    page = client.get(reverse("offer_accept", args=[offer.pk]))
    assert "Answer by 22 Dec 2099" in page.content.decode()


def test_requests_page_asked(eastern, club_admin, other_user, login):
    link = invites.create_link(eastern, created_by=club_admin, label="Flyer")
    jr = JoinRequest.objects.create(
        club=eastern,
        user=other_user,
        source=JoinRequest.Source.LINK,
        link=link,
        created_by=other_user,
    )
    JoinRequest.objects.filter(pk=jr.pk).update(created_at=LATE)
    url = reverse("invites:requests", args=[eastern.slug])
    assert "Asked 22 Dec 2026" in login(club_admin).get(url).content.decode()


def test_links_page_expires(eastern, club_admin, login):
    link = invites.create_link(eastern, created_by=club_admin, label="Flyer")
    ClubInviteLink.objects.filter(pk=link.pk).update(expires_at=FUTURE)
    url = reverse("invites:links", args=[eastern.slug])
    assert "Expires 22 Dec 2099" in login(club_admin).get(url).content.decode()

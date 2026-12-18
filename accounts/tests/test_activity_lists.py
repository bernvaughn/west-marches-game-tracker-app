import pytest
from django.urls import reverse

from accounts.activity import club_statuses, rank_queryset
from accounts.models import Membership
from play_sessions.models import PlayerRSVP
from player_characters.models import Character

from .test_activity import ago, member, session

pytestmark = [pytest.mark.django_db, pytest.mark.story("U396")]


@pytest.fixture
def table(club):
    """An admin, and an active, a new, an inactive and a deactivated player, named out of order."""
    old, recent = session(club, 20), session(club, 10)
    people = {
        "boss": member(club, "boss", is_club_admin=True),
        "a_inactive": member(club, "a_inactive"),
        "b_new": member(club, "b_new", joined=1),
        "c_active": member(club, "c_active"),
        "d_gone": member(club, "d_gone"),
    }
    Membership.objects.filter(pk=people["d_gone"].pk).update(deactivated_at=ago(1))
    for name, m in people.items():
        Character.objects.create(club=club, owner=m, name=f"hero_{name}")
    for s in (old, recent):
        for name in ("boss", "c_active"):
            c = Character.objects.get(owner=people[name])
            s.attendance.create(character=c, played=True)
    return people


def test_pickers_are_ordered_and_hide_deactivated(club, table):
    status = club_statuses(club)
    qs = Character.objects.for_club(club).present().order_by("name")
    names = [c.name for c in rank_queryset(qs, status, "owner_id")]
    assert names == ["hero_boss", "hero_c_active", "hero_b_new", "hero_a_inactive"]


@pytest.mark.parametrize("url_name", ["play_sessions:session_detail", "play_sessions:attendance"])
def test_session_pages_list_active_first(club, table, client, url_name):
    upcoming = session(club, -3)
    for m in table.values():
        PlayerRSVP.objects.create(session=upcoming, member=m, answer="yes")
    client.force_login(table["boss"].user)
    page = client.get(reverse(url_name, args=[club.slug, upcoming.pk])).content.decode()
    assert "Inactive" in page and "New" in page
    assert "hero_d_gone" not in page
    assert page.index("c_active") < page.index("b_new") < page.index("a_inactive")


def test_bulk_award_lists_active_first(club, table, client):
    client.force_login(table["boss"].user)
    page = client.get(reverse("characters:bulk_award", args=[club.slug])).content.decode()
    assert "hero_d_gone" not in page
    assert page.index("hero_c_active") < page.index("hero_b_new") < page.index("hero_a_inactive")


@pytest.mark.story("U657")
def test_old_member_who_never_played_is_not_new_in_a_list(club, table, client):
    member(club, "zed_old", joined=40)
    client.force_login(table["boss"].user)
    page = client.get(reverse("accounts:index", args=[club.slug])).content.decode()
    row = page[page.index("zed_old") :].split("</tr>")[0]
    assert "New" not in row

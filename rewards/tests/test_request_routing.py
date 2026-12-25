import pytest
from django.urls import reverse

from accounts.approval_providers import open_messages
from accounts.inbox_source import SOURCE as MESSAGES
from accounts.models import Membership, Message
from accounts.review_inbox import NOT_FOUND, OPEN_PAGE, InboxDecisionError
from conftest import _member
from play_sessions.models import PlayerRSVP, SessionAttendance, SessionTable
from player_characters.models import Character
from rewards.approvals import pending_reward_requests
from rewards.hooks_inbox import SOURCE

pytestmark = [pytest.mark.story("U1384"), pytest.mark.django_db]


@pytest.fixture
def gm_b(club):
    return _member(club, "gmb@example.com", "GM B", is_game_master=True)


class Req:
    """Stand-in for a request: only the fields the sources read."""

    def __init__(self, club, user):
        self.club = club
        self.user = user
        self.membership = Membership.objects.filter(user=user, club=club).first()


def keys(club, user):
    return {i.item_key for i in SOURCE.items(Req(club, user))}


def seat(session, character, **table):
    row = SessionAttendance.objects.get(session=session, character=character)
    row.table = SessionTable.objects.create(session=session, **table) if table else None
    row.save()


def test_gm_of_the_table_sees_it_other_gm_does_not(
    club, game_master, gm_b, club_admin, character, played_session, reward_request, login
):
    seat(played_session, character, gm=game_master)
    want = {str(reward_request.pk)}
    assert keys(club, game_master) == want
    assert keys(club, gm_b) == set()
    assert keys(club, club_admin) == want
    page = login(game_master).get(reverse("accounts:review_inbox", args=[club.slug]))
    assert "Reward requests" in page.content.decode()
    assert login(gm_b).get(reverse("accounts:review_inbox", args=[club.slug])).status_code == 200


def test_club_table_or_no_table_goes_to_every_gm(
    club, game_master, gm_b, character, played_session, reward_request
):
    assert keys(club, game_master) == keys(club, gm_b) == {str(reward_request.pk)}
    seat(played_session, character, gm=game_master, is_default=True)
    assert keys(club, game_master) == keys(club, gm_b) == {str(reward_request.pk)}


def test_guest_table_goes_to_club_gms_not_the_guest(
    club, game_master, gm_b, character, played_session, reward_request
):
    seat(played_session, character, gm=game_master, gm_is_guest=True)
    assert keys(club, game_master) == set()
    assert keys(club, gm_b) == {str(reward_request.pk)}


def test_no_session_goes_to_every_gm_and_admin(
    club, game_master, gm_b, club_admin, character, make_reward_request
):
    req = make_reward_request(character, None, ask_xp=True)
    for user in (game_master, gm_b, club_admin):
        assert keys(club, user) == {str(req.pk)}


def test_session_without_played_seat_goes_to_admins_only(
    club, game_master, club_admin, character, played_session, reward_request
):
    SessionAttendance.objects.filter(session=played_session).update(played=False)
    assert keys(club, game_master) == set()
    assert keys(club, club_admin) == {str(reward_request.pk)}


def test_count_matches_items_and_players_get_none(
    club, game_master, gm_b, club_admin, player, character, played_session, reward_request
):
    seat(played_session, character, gm=game_master)
    assert pending_reward_requests(Req(club, game_master))[1] == 1
    assert pending_reward_requests(Req(club, gm_b))[1] == 0
    assert pending_reward_requests(Req(club, gm_b))[2] == ""
    assert pending_reward_requests(Req(club, club_admin))[1] == 1
    assert pending_reward_requests(Req(club, player)) is None


def test_messages_leave_out_reward_requests(club, club_admin, reward_request, player, character):
    plain = Message.objects.create(
        club=club, sender=character.owner, body="Hello", kind=Message.Kind.MESSAGE
    )
    req = Req(club, club_admin)
    assert [i.item_key for i in MESSAGES.items(req)] == [str(plain.pk)]
    assert open_messages(req)[1] == 1
    assert keys(club, club_admin) == {str(reward_request.pk)}


def test_preview_and_decide_hide_what_the_gm_cannot_see(
    club, game_master, gm_b, character, played_session, reward_request
):
    seat(played_session, character, gm=game_master)
    key = str(reward_request.pk)
    for call in (
        lambda: SOURCE.preview(Req(club, gm_b), key),
        lambda: SOURCE.decide(Req(club, gm_b), key, "approve", ""),
        lambda: SOURCE.decide(Req(club, game_master), "x", "approve", ""),
    ):
        with pytest.raises(InboxDecisionError) as err:
            call()
        assert err.value.args[0] == NOT_FOUND or err.value.code == NOT_FOUND
    assert "Rewards from" in SOURCE.preview(Req(club, game_master), key)
    with pytest.raises(InboxDecisionError):
        SOURCE.decide(Req(club, game_master), key, "approve", "")
    assert OPEN_PAGE


def test_wrapup_lists_only_the_tables_requests(
    club, game_master, other_player, character, played_session, make_reward_request, login
):
    other = Character.objects.create(
        club=club, owner=Membership.objects.get(user=other_player, club=club), name="Cora"
    )
    for c in (character, other):
        PlayerRSVP.objects.get_or_create(
            session=played_session, member=c.owner, defaults={"answer": "yes"}
        )
    SessionAttendance.objects.create(session=played_session, character=other, played=True)
    seat(played_session, character, gm=game_master)
    seat(played_session, other, gm=_member(club, "gmc@example.com", "GM C", is_game_master=True))
    mine = make_reward_request(character, played_session, coins=1)
    make_reward_request(other, played_session, coins=2)
    table = SessionTable.objects.get(session=played_session, gm=game_master)
    url = reverse("play_sessions:wrapup", args=[club.slug, played_session.pk])
    resp = login(game_master).get(url, {"table": table.pk})
    assert resp.context["wrapup_requests"] == [mine]


def test_success_text_and_rewards_page_list_open_requests(
    club, player, character, played_session, make_reward_request, reward_request, login
):
    nosession = make_reward_request(character, None, ask_xp=True)
    answered = make_reward_request(character, played_session, status=Message.Status.CLOSED, coins=9)
    client = login(player)
    url = reverse("rewards:character_rewards", args=[club.slug, character.pk])
    resp = client.get(url)
    listed = [i["rr"] for i in resp.context["open_requests"]]
    assert listed == [reward_request, nosession]
    assert answered not in listed
    html = resp.content.decode()
    assert "Waiting for an answer" in html
    assert "before joining the app" in html.lower()
    form = reverse("rewards:request_new", args=[club.slug, character.pk])
    post = client.post(
        form,
        {
            "session": str(played_session.pk),
            "ask_xp": "on",
            "source": "x",
            "line-TOTAL_FORMS": "20",
            "line-INITIAL_FORMS": "0",
            "line-MIN_NUM_FORMS": "0",
            "line-MAX_NUM_FORMS": "20",
        },
        follow=True,
    )
    assert "Request sent to your game master and the club admins." in post.content.decode()


def test_gm_goes_back_to_the_review_inbox(club, game_master, club_admin, reward_request, login):
    inbox = reverse("accounts:review_inbox", args=[club.slug])
    grant = reverse("rewards:grant", args=[club.slug, reward_request.pk])
    page = login(game_master).get(grant)
    assert f'href="{inbox}?source=reward_requests"' in page.content.decode()
    admin_page = login(club_admin).get(grant)
    assert reverse("accounts:message_inbox", args=[club.slug]) in admin_page.content.decode()
    resp = login(game_master).post(
        reverse("rewards:decline", args=[club.slug, reward_request.pk]), {"note": "No."}
    )
    assert resp.status_code == 302
    assert resp.url == f"{inbox}?source=reward_requests"

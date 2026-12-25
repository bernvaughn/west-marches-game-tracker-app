import pytest
from django.urls import reverse

from accounts import bulk_invites
from accounts.models import JoinRequest, Membership, User, WhitelistEntry
from mail.models import EmailMessage

pytestmark = pytest.mark.django_db


def _url(club):
    return reverse("accounts:whitelist", args=[club.slug])


def _post(client, club, lines, role="player", link=False):
    data = {"bulk-lines": lines, "bulk-role": role}
    if link:
        data["bulk-send_welcome_link"] = "on"
    return client.post(_url(club), data)


@pytest.mark.story("U1350")
def test_parser_reads_three_formats():
    text = 'a@x.com\n\nBo Bee <B@X.com>\nc@x.com, "Cy Sea"\n'
    parsed, errors = bulk_invites.parse_lines(text)
    assert errors == []
    assert [(p.number, p.email, p.name) for p in parsed] == [
        (1, "a@x.com", ""),
        (3, "b@x.com", "Bo Bee"),
        (4, "c@x.com", "Cy Sea"),
    ]


@pytest.mark.story("U1351")
def test_parser_names_bad_repeat_long_and_line_51():
    text = "ok@x.com\nnope\nOK@x.com\nd@x.com, " + "n" * 101
    parsed, errors = bulk_invites.parse_lines(text)
    assert [n for n, _ in errors] == [2, 3, 4]
    assert "line 1" in errors[1][1]
    _, errors = bulk_invites.parse_lines("\n".join(f"p{i}@x.com" for i in range(51)))
    assert errors and errors[0][0] == 51


@pytest.mark.story("U1350")
def test_bulk_invites_new_and_existing_with_role(club, club_admin, player, login):
    User.objects.create_user("acct@x.com", password="x" * 12)
    resp = _post(login(club_admin), club, f"new@x.com, New\nacct@x.com\n{player.email}", "gm")
    assert resp.status_code == 200
    body = resp.content.decode()
    assert "Already a member" in body and "Offered to an existing account" in body
    member = Membership.objects.get(club=club, user__email="new@x.com")
    assert member.is_game_master and not member.is_club_admin
    assert JoinRequest.objects.filter(club=club, user__email="acct@x.com", is_game_master=True)
    assert "no-cache" in resp["Cache-Control"]


@pytest.mark.story("U1352")
def test_tick_off_shows_temporary_password(club, club_admin, login):
    body = _post(login(club_admin), club, "solo@x.com").content.decode()
    assert "Temporary password" in body and "Invited" in body


@pytest.mark.story("U1352")
def test_tick_on_queues_link_wording(club, club_admin, login):
    body = _post(login(club_admin), club, "solo@x.com", link=True).content.decode()
    assert "Sign-in link queued for solo@x.com." in body
    assert EmailMessage.objects.filter(to_address="solo@x.com").exists()
    user = User.objects.get(email="solo@x.com")
    assert not user.has_usable_password()
    assert user.temporary_password_expires_at is None
    assert "Copy any temporary password" not in body


@pytest.mark.story("U1351")
def test_bad_line_stops_batch_and_keeps_text(club, club_admin, login):
    text = "good@x.com\nnot-an-email"
    resp = _post(login(club_admin), club, text)
    body = resp.content.decode()
    assert "Line 2" in body and "good@x.com" in body
    assert not User.objects.filter(email="good@x.com").exists()
    assert not WhitelistEntry.objects.filter(club=club, email="good@x.com").exists()


@pytest.mark.story("U1351")
def test_unconfirmed_account_stops_batch(club, club_admin, login):
    from django.utils import timezone

    User.objects.create_user("un@x.com", password="x" * 12, email_unconfirmed_since=timezone.now())
    resp = _post(login(club_admin), club, "fine@x.com\nun@x.com")
    assert "Line 2" in resp.content.decode()
    assert not User.objects.filter(email="fine@x.com").exists()


@pytest.mark.story("U1351")
def test_full_plan_stops_batch_and_creates_nothing(club, club_admin, login, monkeypatch):
    from accounts.plan_limits import Check, LimitReached

    def full(club, resource, n=1):
        raise LimitReached(Check(False, resource, 5, 5, "free", "The club is full."))

    monkeypatch.setattr(bulk_invites, "require_room", full)
    resp = _post(login(club_admin), club, "a@x.com\nb@x.com")
    assert "The club is full." in resp.content.decode()
    assert not User.objects.filter(email__in=["a@x.com", "b@x.com"]).exists()
    assert not EmailMessage.objects.exists()


@pytest.mark.story("U1351")
def test_mid_run_error_rolls_back(club, club_admin, login, monkeypatch):
    from accounts import invites

    User.objects.create_user("acct@x.com", password="x" * 12)

    def boom(*a, **k):
        raise invites.InviteError("Race lost.")

    monkeypatch.setattr(invites, "offer_by_email", boom)
    resp = _post(login(club_admin), club, "first@x.com\nacct@x.com")
    assert "Race lost." in resp.content.decode()
    assert not User.objects.filter(email="first@x.com").exists()


@pytest.mark.story("U1350")
def test_player_gets_403_and_single_form_still_works(club, player, club_admin, login):
    assert _post(login(player), club, "a@x.com").status_code == 403
    resp = login(club_admin).post(_url(club), {"email": "one@x.com", "display_name": "One"})
    assert resp.status_code == 200
    assert Membership.objects.filter(club=club, user__email="one@x.com").exists()

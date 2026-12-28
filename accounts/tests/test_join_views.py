"""Join a club from an invite link (story U556)."""

import re
from datetime import timedelta

import pytest
from django.core.cache import cache
from django.test import Client, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts import invites
from accounts.models import ClubInviteLink, JoinRequest, Membership, User
from mail.models import EmailMessage

pytestmark = pytest.mark.django_db

JOIN_CACHE_SETTINGS = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "join-view-tests",
    }
}


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()


def make_link(club, admin, **kwargs):
    return invites.create_link(club, created_by=admin, **kwargs)


def join_url(token):
    return reverse("join", args=[token])


def new_account_url(token):
    return reverse("join_new_account", args=[token])


# --- GET: live and dead links ---


@pytest.mark.story("U556")
def test_get_live_link_signed_out(club, club_admin):
    link = make_link(club, club_admin)
    response = Client().get(join_url(link.token))
    assert response.status_code == 200
    body = response.content.decode()
    assert club.name in body
    assert "{{" not in body
    assert "Sign in" in body
    assert "Make an account" in body
    assert reverse("login") + "?next=" in body
    assert new_account_url(link.token) in body


@pytest.mark.story("U556")
@pytest.mark.parametrize("how", ["unknown", "disabled", "expired"])
def test_get_dead_link_shows_plain_message(club, club_admin, how):
    if how == "unknown":
        response = Client().get(join_url("no-such-token"))
    else:
        link = make_link(club, club_admin)
        if how == "disabled":
            invites.disable_link(link)
        else:
            ClubInviteLink.objects.filter(pk=link.pk).update(
                expires_at=timezone.now() - timedelta(days=1)
            )
        response = Client().get(join_url(link.token))
    assert response.status_code == 404
    assert "This link no longer works. Ask a club admin for a new one." in response.content.decode()


@pytest.mark.story("U556")
def test_get_dead_link_in_demo_mode(club, club_admin, settings):
    link = make_link(club, club_admin)
    settings.DEMO_MODE = True
    response = Client().get(join_url(link.token))
    assert response.status_code == 302
    assert response.url == "/demo/"
    assert JoinRequest.objects.count() == 0


@pytest.mark.story("U556")
def test_post_to_dead_link_makes_no_request(club, club_admin):
    link = make_link(club, club_admin)
    invites.disable_link(link)
    Client().post(join_url(link.token))
    assert JoinRequest.objects.count() == 0


# --- Signed in: ask to join ---


@pytest.mark.story("U556")
def test_signed_in_asks_to_join(club, club_admin, login):
    link = make_link(club, club_admin)
    joiner = User.objects.create_user("joiner@example.com", password="pw", display_name="Joiner")
    client = login(joiner)
    response = client.post(join_url(link.token))
    assert response.status_code == 302
    assert response.url == join_url(link.token)
    requests = JoinRequest.objects.filter(club=club, user=joiner)
    assert requests.count() == 1
    request = requests.first()
    assert request.status == JoinRequest.Status.PENDING
    assert request.source == JoinRequest.Source.LINK
    assert request.link == link
    assert not Membership.objects.filter(club=club, user=joiner).exists()

    # A second POST still gives a single row.
    client.post(join_url(link.token))
    assert JoinRequest.objects.filter(club=club, user=joiner).count() == 1

    response = client.get(join_url(link.token))
    assert response.status_code == 200
    assert "Your request is waiting for a club admin." in response.content.decode()


@pytest.mark.story("U556")
def test_member_sees_club_link(club, club_admin, player, login):
    client = login(player)
    response = client.get(join_url(make_link(club, club_admin).token))
    assert response.status_code == 200
    body = response.content.decode()
    assert "You are already in this club." in body
    assert reverse("club_home", args=[club.slug]) in body


@pytest.mark.story("U556")
def test_email_offer_pending_shows_home_page_text(club, club_admin, login):
    user = User.objects.create_user("invitee@example.com", password="pw", display_name="Invitee")
    invites.offer_by_email(club, user.email, created_by=club_admin)
    link = make_link(club, club_admin)
    client = login(user)
    response = client.get(join_url(link.token))
    assert response.status_code == 200
    body = response.content.decode()
    assert "This club invited you. Accept it on your home page." in body
    assert reverse("home") in body


# --- Sign up through the link ---


def sign_up_post(client, token, email, password="Abcd1234!"):
    return client.post(
        new_account_url(token),
        {
            "email": email,
            "display_name": "Newbie",
            "password1": password,
            "password2": password,
        },
    )


@pytest.mark.story("U959")
def test_sign_up_valid_post(club, club_admin):
    link = make_link(club, club_admin)
    client = Client()
    response = sign_up_post(client, link.token, "newbie@example.com")
    assert response.status_code == 302
    assert response.url == reverse("join_check_email", args=[link.token])
    user = User.objects.get(email="newbie@example.com")
    assert "_auth_user_id" not in client.session
    requests = JoinRequest.objects.filter(club=club, user=user)
    assert requests.count() == 1
    assert requests.first().source == JoinRequest.Source.LINK
    assert not Membership.objects.filter(club=club, user=user).exists()
    assert user.email_unconfirmed_since is not None
    assert EmailMessage.objects.filter(kind="join_confirm", to_address=user.email).count() == 1


@pytest.mark.story("U959")
def test_sign_up_existing_email(club, club_admin):
    link = make_link(club, club_admin)
    owner = User.objects.create_user("taken@example.com", password="pw")
    old_hash = owner.password
    before = User.objects.count()
    client = Client()
    response = sign_up_post(client, link.token, "TAKEN@EXAMPLE.COM")
    assert response.status_code == 302
    assert response.url == reverse("join_check_email", args=[link.token])
    assert "_auth_user_id" not in client.session
    assert User.objects.count() == before
    assert JoinRequest.objects.count() == 0
    owner.refresh_from_db()
    assert owner.password == old_hash
    assert not EmailMessage.objects.filter(kind="join_confirm").exists()
    notice = EmailMessage.objects.get(kind="join_existing")
    assert notice.to_address == "taken@example.com"
    text = notice.payload.text
    assert "You already have an account" in text
    assert reverse("login") in text
    assert reverse("mail_public:forgot_password") in text


@pytest.mark.story("U959")
def test_check_email_page_is_the_same_for_both_cases(club, club_admin):
    link = make_link(club, club_admin)
    User.objects.create_user("taken@example.com", password="pw")
    pages = []
    for email in ("fresh@example.com", "taken@example.com"):
        client = Client()
        response = sign_up_post(client, link.token, email)
        page = client.get(response.url)
        assert page.status_code == 200
        pages.append(
            re.sub(r"[A-Za-z0-9]{64}", "TOKEN", page.content.decode().replace(email, "ADDRESS"))
        )
    assert "We sent an email to ADDRESS. Open it to go on." in pages[0]
    assert pages[0] == pages[1]


@pytest.mark.story("U959")
def test_sign_up_race_gives_the_same_redirect(club, club_admin, monkeypatch):
    link = make_link(club, club_admin)
    User.objects.create_user("race@example.com", password="pw")
    from django.db import IntegrityError

    monkeypatch.setattr(
        "accounts.forms.join.JoinSignUpForm.clean_email",
        lambda self: setattr(self, "existing_user", None) or "race@example.com",
    )

    def boom(*args, **kwargs):
        raise IntegrityError("duplicate")

    monkeypatch.setattr(User.objects, "create_user", boom)
    response = sign_up_post(Client(), link.token, "race@example.com")
    assert response.status_code == 302
    assert response.url == reverse("join_check_email", args=[link.token])
    assert JoinRequest.objects.count() == 0
    assert EmailMessage.objects.filter(kind="join_existing").count() == 1


@pytest.mark.story("U959")
@override_settings(CACHES=JOIN_CACHE_SETTINGS)
def test_second_sign_up_for_taken_address_sends_one_notice_an_hour(club, club_admin, monkeypatch):
    monkeypatch.setattr("accounts.ratelimit.time.time", lambda: 1_700_000_000.0)
    link = make_link(club, club_admin)
    User.objects.create_user("taken@example.com", password="pw")
    for _ in range(2):
        sign_up_post(Client(), link.token, "taken@example.com")
    assert EmailMessage.objects.filter(kind="join_existing").count() == 1


@pytest.mark.story("U959")
def test_check_email_without_session_goes_to_join(club, club_admin):
    link = make_link(club, club_admin)
    response = Client().get(reverse("join_check_email", args=[link.token]))
    assert response.status_code == 302
    assert response.url == join_url(link.token)


@pytest.mark.story("U959")
def test_weak_password_errors_look_the_same_for_both_cases(club, club_admin):
    link = make_link(club, club_admin)
    User.objects.create_user("taken@example.com", password="pw")
    bodies = []
    for email in ("fresh@example.com", "taken@example.com"):
        response = sign_up_post(Client(), link.token, email, password="Password1")
        assert response.status_code == 200
        body = response.content.decode()
        assert "At least one special character." in body
        assert '<li class="text-danger">' in body
        assert "already have an account" not in body.lower().replace(
            "already have an account? sign in", ""
        )
        bodies.append(body.replace(email, "ADDRESS"))
    assert len(bodies[0]) == len(bodies[1])


@pytest.mark.story("U556")
def test_sign_up_weak_password_and_mismatch(club, club_admin):
    link = make_link(club, club_admin)
    client = Client()
    response = client.post(
        new_account_url(link.token),
        {
            "email": "weak@example.com",
            "display_name": "Weak",
            "password1": "Password1",
            "password2": "Password1",
        },
    )
    assert response.status_code == 200
    body = response.content.decode()
    assert "At least one special character." in body
    assert '<li class="text-danger">' in body
    assert not User.objects.filter(email="weak@example.com").exists()

    response = client.post(
        new_account_url(link.token),
        {
            "email": "mismatch@example.com",
            "display_name": "Mismatch",
            "password1": "Abcd1234!",
            "password2": "Abcd1234?",
        },
    )
    assert response.status_code == 200
    assert "The two passwords do not match." in response.content.decode()
    assert not User.objects.filter(email="mismatch@example.com").exists()


@pytest.mark.story("U556")
def test_sign_up_get_when_signed_in_redirects(club, club_admin, login):
    link = make_link(club, club_admin)
    client = login(club_admin)
    response = client.get(new_account_url(link.token))
    assert response.status_code == 302
    assert response.url == join_url(link.token)


# --- Rate limits ---


@pytest.mark.story("U556")
@override_settings(CACHES=JOIN_CACHE_SETTINGS, RATELIMIT_JOIN_ATTEMPTS=2)
def test_join_post_rate_limited(club, club_admin, login):
    link = make_link(club, club_admin)
    joiner = User.objects.create_user("joiner@example.com", password="pw")
    client = login(joiner)
    url = join_url(link.token)
    for _ in range(2):
        response = client.post(url)
        assert response.status_code == 302, response.content.decode()
    response = client.post(url)
    assert response.status_code == 429
    assert "Too many attempts" in response.content.decode()
    # GETs do not count
    response = client.get(url)
    assert response.status_code == 200


@pytest.mark.story("U556")
@override_settings(CACHES=JOIN_CACHE_SETTINGS, RATELIMIT_SIGNUP_ATTEMPTS=2)
def test_signup_post_rate_limited(club, club_admin):
    link = make_link(club, club_admin)
    client = Client()
    url = new_account_url(link.token)
    for i in range(2):
        response = client.post(
            url,
            {
                "email": f"signup{i}@example.com",
                "display_name": "Sign",
                "password1": "Abcd1234!",
                "password2": "Abcd1234!",
            },
        )
        assert response.status_code == 302, response.content.decode()
    response = client.post(
        url,
        {
            "email": "third@example.com",
            "display_name": "Third",
            "password1": "Abcd1234!",
            "password2": "Abcd1234!",
        },
    )
    assert response.status_code == 429
    # GETs do not count (fresh client, the previous one is signed in)
    response = Client().get(url)
    assert response.status_code == 200


# --- First five minutes: join page and account form (U720, U721) ---


@pytest.mark.story("U720")
def test_signed_out_join_page_shows_brand_and_approval_note(club, club_admin):
    link = make_link(club, club_admin)
    body = Client().get(join_url(link.token)).content.decode()
    assert "wm-auth-brand" in body
    assert "keeps your club's characters, shops and quests in one place." in body
    assert "A club admin approves requests. You get an email." in body


@pytest.mark.story("U720")
def test_signed_out_join_page_make_account_is_primary(club, club_admin):
    link = make_link(club, club_admin)
    body = Client().get(join_url(link.token)).content.decode()
    make = body.index(f'class="btn btn-primary w-100" href="{new_account_url(link.token)}"')
    sign_in = body.index('class="btn btn-outline-primary w-100" href="' + reverse("login"))
    assert make < sign_in


@pytest.mark.story("U720")
def test_signed_out_join_page_has_no_character_chip(club, club_admin):
    link = make_link(club, club_admin)
    body = Client().get(join_url(link.token)).content.decode()
    assert "No character" not in body
    assert "wm-shortcuts" not in body


@pytest.mark.story("U720")
def test_ask_to_join_state_shows_approval_note(club, club_admin):
    link = make_link(club, club_admin)
    user = User.objects.create_user("newbie@example.com", password="pw-12345-abc")
    client = Client()
    client.force_login(user)
    body = client.get(join_url(link.token)).content.decode()
    assert "Ask to join" in body
    assert "A club admin approves requests. You get an email." in body


@pytest.mark.story("U721")
def test_new_account_form_labels_and_link_space(club, club_admin):
    link = make_link(club, club_admin)
    body = Client().get(new_account_url(link.token)).content.decode()
    assert ">Password<" in body
    assert ">Password again<" in body
    assert "Password1" not in body
    assert "Password2" not in body
    assert "wm-auth-links mt-4" in body


# --- No club menu on the join page (U934) ---

CLUB_MENU_MARKERS = ["wm-bottom-bar", "club-switcher", "wm-shortcuts", "wm-has-bottom-bar"]


def assert_no_club_menu(body):
    for marker in CLUB_MENU_MARKERS:
        assert marker not in body, marker


@pytest.mark.story("U934")
def test_waiting_person_sees_no_club_menu(club, club_admin, login):
    link = make_link(club, club_admin)
    joiner = User.objects.create_user("wait@example.com", password="pw", display_name="Wait")
    client = login(joiner)
    client.post(join_url(link.token))
    body = client.get(join_url(link.token)).content.decode()
    assert f"Join {club.name}" in body
    assert "Your request is waiting for a club admin." in body
    assert_no_club_menu(body)


@pytest.mark.story("U934")
def test_unconfirmed_person_sees_no_club_menu(club, club_admin, login):
    link = make_link(club, club_admin)
    joiner = User.objects.create_user("unconf@example.com", password="pw", display_name="Unconf")
    User.objects.filter(pk=joiner.pk).update(email_unconfirmed_since=timezone.now())
    client = login(User.objects.get(pk=joiner.pk))
    body = client.get(join_url(link.token)).content.decode()
    assert f"Join {club.name}" in body
    assert_no_club_menu(body)


@pytest.mark.story("U934")
def test_member_of_another_club_sees_no_menu_of_new_club(club, club_admin, player, login):
    other = type(club).objects.create(name="Other Table", slug="other-table")
    Membership.objects.create(club=other, user=player)
    link = make_link(club, club_admin)
    body = login(player).get(join_url(link.token)).content.decode()
    assert f"Join {club.name}" in body
    assert_no_club_menu(body)


@pytest.mark.story("U934")
def test_join_pages_keep_club_name(club, club_admin, player, login):
    link = make_link(club, club_admin)
    body = Client().get(join_url(link.token)).content.decode()
    assert f"Join {club.name}" in body
    body = Client().get(new_account_url(link.token)).content.decode()
    assert f"Join {club.name}" in body
    body = login(player).get(join_url(link.token)).content.decode()
    assert f"Open {club.name}" in body
    assert reverse("club_home", args=[club.slug]) in body


@pytest.mark.story("U925")
def test_new_account_page_lists_password_rules_first(club, club_admin):
    link = make_link(club, club_admin)
    response = Client().get(new_account_url(link.token))
    assert response.status_code == 200
    body = response.content.decode()
    assert "At least 8 characters." in body
    assert "At least one uppercase letter." in body
    assert "Not met" not in body
    assert "last 5 passwords" not in body
    assert 'aria-describedby="id_password1_helptext"' in body


@pytest.mark.story("U1050")
def test_join_page_member_line_needs_three_members(club, club_admin, player):
    link = make_link(club, club_admin)
    body = Client().get(join_url(link.token)).content.decode()
    assert "people play in this club" not in body
    for n in range(3):
        extra = User.objects.create_user(f"p{n}@example.com", password="pw", display_name=f"P{n}")
        extra.last_login = timezone.now()
        extra.save()
        Membership.objects.create(user=extra, club=club)
    body = Client().get(join_url(link.token)).content.decode()
    assert "3 people play in this club." in body


@pytest.mark.story("U1368")
def test_join_count_leaves_out_admins_gms_and_never_signed_in(club, club_admin):
    link = make_link(club, club_admin)
    now = timezone.now()
    for n, flags in enumerate([{"is_game_master": True}, {"is_club_admin": True}, {}]):
        u = User.objects.create_user(f"x{n}@example.com", password="pw", display_name=f"X{n}")
        u.last_login = now if flags else None
        u.save()
        Membership.objects.create(user=u, club=club, **flags)
    for n in range(2):
        u = User.objects.create_user(f"y{n}@example.com", password="pw", display_name=f"Y{n}")
        u.last_login = now
        u.save()
        Membership.objects.create(user=u, club=club)
    assert "people play in this club" not in Client().get(join_url(link.token)).content.decode()
    u = User.objects.create_user("y9@example.com", password="pw", display_name="Y9")
    u.last_login = now
    u.save()
    Membership.objects.create(user=u, club=club)
    assert "3 people play in this club." in Client().get(join_url(link.token)).content.decode()


@pytest.mark.story("U1366")
def test_signed_out_page_points_to_sign_in_and_shows_check_email_only_with_marker(club, club_admin):
    link = make_link(club, club_admin)
    client = Client()
    body = client.get(join_url(link.token)).content.decode()
    assert "Already asked?" in body
    assert "We sent an email to" not in body
    session = client.session
    session["join_check_email"] = "someone@example.com"
    session.save()
    body = client.get(join_url(link.token)).content.decode()
    assert "We sent an email to someone@example.com" in body


@pytest.mark.story("U1367")
def test_join_text_follows_the_link(club, club_admin):
    normal = Client().get(join_url(make_link(club, club_admin).token)).content.decode()
    assert "A club admin approves requests." in normal
    auto = make_link(club, club_admin, auto_approve=True)
    body = Client().get(join_url(auto.token)).content.decode()
    assert "You can join right away after you confirm your email." in body
    assert "A club admin approves requests." not in body


@pytest.mark.story("U1050")
def test_shortcut_letters_hidden_on_coarse_pointer_css():
    from pathlib import Path

    css = Path("static/css/areas/accounts.css").read_text()
    start = css.index("@media (hover: none) and (pointer: coarse)")
    block = css[start : css.index("}\n}", start)]
    assert ".wm-shortcut-key" in block


@pytest.mark.story("U234101")
def test_auto_link_heading_says_join(club, club_admin):
    link = make_link(club, club_admin, auto_approve=True)
    body = Client().get(join_url(link.token)).content.decode()
    assert "Join this club." in body
    assert "Ask to join this club." not in body


@pytest.mark.story("U234101")
def test_approval_link_heading_says_ask(club, club_admin):
    link = make_link(club, club_admin, auto_approve=False)
    body = Client().get(join_url(link.token)).content.decode()
    assert "Ask to join this club." in body


@pytest.mark.story("U234101")
def test_signed_in_auto_link_button_says_join(club, club_admin, django_user_model):
    link = make_link(club, club_admin, auto_approve=True)
    user = django_user_model.objects.create_user(email="p@example.com", password="x")
    client = Client()
    client.force_login(user)
    body = client.get(join_url(link.token)).content.decode()
    assert ">Join this club</button>" in body

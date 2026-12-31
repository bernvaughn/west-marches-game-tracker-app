import pytest
from django.core.cache import cache
from django.test import Client, override_settings
from django.urls import reverse

from accounts import passwords
from accounts.models import JoinRequest, Membership, User, WhitelistEntry
from downtime.models import DowntimePointEntry
from mail.models import EmailMessage
from player_characters.models import Character


def wl(club):
    return reverse("accounts:whitelist", args=[club.slug])


def idx(club):
    return reverse("accounts:index", args=[club.slug])


def test_whitelist_form_renders_club_admin_and_help_texts(club, club_admin, login):
    resp = login(club_admin).get(wl(club))
    body = resp.content.decode()
    assert "Club admin" in body
    assert "Manages members, items, shops, maps and the inbox." in body
    assert "Game master" in body
    assert "Runs games and awards loot." in body


@pytest.fixture
def known_temp(monkeypatch):
    monkeypatch.setattr(passwords, "generate_temporary_password", lambda: "Temp-Pass-123")
    return "Temp-Pass-123"


@pytest.mark.story("U1")
def test_new_email_creates_user_membership_entry(club, club_admin, login):
    resp = login(club_admin).post(
        wl(club), {"email": "New@Example.com", "display_name": "Newbie", "is_game_master": "on"}
    )
    assert resp.status_code == 200
    user = User.objects.get(email="new@example.com")
    m = Membership.objects.get(user=user, club=club)
    assert m.is_game_master and not m.is_club_admin
    assert WhitelistEntry.objects.filter(club=club, email="new@example.com").exists()


@pytest.mark.story("U861")
@pytest.mark.parametrize(("required", "level", "xp"), [(True, 5, 6500), (False, None, None)])
def test_whitelist_character_starts_at_base_xp(club, club_admin, login, required, level, xp):
    club.starting_level = 5
    club.require_starting_level = required
    club.save(update_fields=["starting_level", "require_starting_level"])

    response = login(club_admin).post(
        wl(club), {"email": "new@example.com", "character_name": "Borin"}
    )

    assert response.status_code == 200
    character = Character.objects.get(club=club, owner__user__email="new@example.com", name="Borin")
    assert character.level == level
    assert character.xp == xp


@pytest.mark.story("U133")
def test_whitelist_club_admin_only(club, club_admin, login):
    resp = login(club_admin).post(
        wl(club), {"email": "admin-only@example.com", "is_club_admin": "on"}
    )
    assert resp.status_code == 200
    user = User.objects.get(email="admin-only@example.com")
    m = Membership.objects.get(user=user, club=club)
    assert m.is_club_admin and not m.is_game_master


@pytest.mark.story("U133")
def test_whitelist_both_roles(club, club_admin, login):
    resp = login(club_admin).post(
        wl(club),
        {"email": "both@example.com", "is_club_admin": "on", "is_game_master": "on"},
    )
    assert resp.status_code == 200
    user = User.objects.get(email="both@example.com")
    m = Membership.objects.get(user=user, club=club)
    assert m.is_club_admin and m.is_game_master


@pytest.mark.story("U133")
def test_whitelist_neither_role(club, club_admin, login):
    resp = login(club_admin).post(wl(club), {"email": "player-only@example.com"})
    assert resp.status_code == 200
    user = User.objects.get(email="player-only@example.com")
    m = Membership.objects.get(user=user, club=club)
    assert not m.is_club_admin and not m.is_game_master


@pytest.mark.story("U558")
def test_existing_user_from_other_club_gets_offer_not_membership(
    club, club_admin, club_b_member, login
):
    resp = login(club_admin).post(
        wl(club),
        {
            "email": club_b_member.email,
            "display_name": "B Member",
            "is_game_master": "on",
            "character_name": "Borin",
        },
        follow=True,
    )
    assert resp.status_code == 200
    assert User.objects.filter(email=club_b_member.email).count() == 1
    assert Membership.objects.filter(user=club_b_member, club=club).count() == 0
    assert not Character.objects.filter(club=club, owner__user=club_b_member).exists()
    offer = JoinRequest.objects.get(club=club, user=club_b_member, source=JoinRequest.Source.EMAIL)
    assert offer.status == JoinRequest.Status.PENDING
    assert offer.is_game_master
    assert offer.character_name == "Borin"
    assert f"We asked {club_b_member.email} to join." in resp.content.decode()
    messages_qs = EmailMessage.objects.filter(
        club=club, user=club_b_member, kind=EmailMessage.Kind.WELCOME
    )
    assert messages_qs.count() == 1
    assert reverse("offer_accept", args=[offer.pk]) in messages_qs.first().payload.text


@pytest.mark.story("U1")
def test_already_member_changes_nothing(club, club_admin, player, login):
    resp = login(club_admin).post(
        wl(club), {"email": player.email, "character_name": "Ghost"}, follow=True
    )
    assert "already a member" in resp.content.decode()
    assert not Character.objects.filter(name="Ghost").exists()
    assert Membership.objects.filter(club=club).count() == 2
    assert "temp-password" not in resp.content.decode()


@pytest.mark.story("U1")
def test_character_name_creates_owned_character(club, club_admin, login):
    login(club_admin).post(wl(club), {"email": "n@example.com", "character_name": "Borin"})
    m = Membership.objects.get(user__email="n@example.com", club=club)
    c = Character.objects.get(name="Borin")
    assert c.club == club and c.owner == m


@pytest.mark.story("U919")
def test_character_name_gives_starting_points(club, club_admin, login):
    login(club_admin).post(wl(club), {"email": "n@example.com", "character_name": "Borin"})
    entry = DowntimePointEntry.objects.get(character__name="Borin")
    assert entry.delta == 2 and entry.created_by == club_admin


@pytest.mark.story("U20")
def test_temp_password_shown_once_and_works(club, club_admin, login, known_temp):
    client = login(club_admin)
    resp = client.post(wl(club), {"email": "n@example.com"})
    assert known_temp in resp.content.decode()
    assert "no-store" in resp["Cache-Control"]
    assert Client().login(username="n@example.com", password=known_temp)
    assert User.objects.get(email="n@example.com").must_change_password is True
    assert known_temp not in client.get(wl(club)).content.decode()


@pytest.mark.story("U17")
def test_player_sees_no_emails(club, club_admin, player, login):
    body = login(player).get(idx(club)).content.decode()
    assert "admin@example.com" not in body and "player@example.com" not in body
    assert "Admin" in body


@pytest.mark.story("U17")
def test_admins_see_emails(club, club_admin, player, site_admin, login):
    for u in (club_admin, site_admin):
        body = login(u).get(idx(club)).content.decode()
        assert "player@example.com" in body


@pytest.mark.story("U17")
def test_reset_link_only_for_admin(club, club_admin, player, login):
    m = Membership.objects.get(user=player, club=club)
    url = reverse("accounts:reset_password", args=[club.slug, m.id])
    assert url in login(club_admin).get(idx(club)).content.decode()
    assert url not in login(player).get(idx(club)).content.decode()


@pytest.mark.story("U12")
def test_other_club_member_gets_404(club, club_b_member, login):
    c = login(club_b_member)
    assert c.get(idx(club)).status_code == 404
    assert c.get(wl(club)).status_code == 404


@pytest.mark.story("U12")
def test_admin_cannot_whitelist_into_other_club(other_club, club_admin, login):
    resp = login(club_admin).post(wl(other_club), {"email": "x@example.com"})
    assert resp.status_code == 404
    assert not User.objects.filter(email="x@example.com").exists()
    assert not Membership.objects.filter(club=other_club).exists()


@pytest.mark.story("U1")
def test_player_forbidden_on_whitelist(club, player, login):
    c = login(player)
    assert c.get(wl(club)).status_code == 403
    assert c.post(wl(club), {"email": "x@example.com"}).status_code == 403


RATELIMIT_CACHE_SETTINGS = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "whitelist-rate-limit-tests",
    }
}


@pytest.mark.story("U1")
@override_settings(CACHES=RATELIMIT_CACHE_SETTINGS)
def test_whitelist_rate_limit_allows_under_limit(club, club_admin, login):
    cache.clear()
    client = login(club_admin)
    resp = client.post(wl(club), {"email": "rate-under@example.com", "display_name": "Ratey"})
    assert resp.status_code == 200
    assert User.objects.get(email="rate-under@example.com")


@pytest.mark.story("U1")
@override_settings(CACHES=RATELIMIT_CACHE_SETTINGS)
def test_whitelist_rate_limit_rejects_over_limit(club, club_admin, login):
    cache.clear()
    client = login(club_admin)
    for i in range(30):
        resp = client.post(
            wl(club), {"email": f"whitelist-rate-{i}@example.com", "display_name": f"Wh{i}"}
        )
        assert resp.status_code == 200
    resp = client.post(wl(club), {"email": "rate-overflow@example.com", "display_name": "Overflow"})
    assert resp.status_code == 429
    assert resp["Retry-After"]
    assert not User.objects.filter(email="rate-overflow@example.com").exists()


def _welcome_post(login, club, club_admin, email):
    return login(club_admin).post(
        wl(club),
        {
            "email": email,
            "display_name": "P",
            "character_name": "",
            "send_welcome_link": "on",
        },
        follow=True,
    )


def _page_text(resp):
    return " ".join(str(m) for m in resp.context["messages"])


@pytest.mark.story("U1353")
@override_settings(MAIL_ENABLED=True)
def test_queued_welcome_says_link_queued(club, club_admin, login):
    resp = _welcome_post(login, club, club_admin, "q@example.com")
    text = _page_text(resp)
    assert "Sign-in link queued for q@example.com." in text
    assert "7 days" in text
    assert "Welcome email sent" not in resp.content.decode()


@pytest.mark.story("U1353")
@override_settings(MAIL_ENABLED=True)
def test_suppressed_welcome_gives_the_reason(club, club_admin, login):
    resp = _welcome_post(login, club, club_admin, "s@example.invalid")
    text = _page_text(resp)
    assert "Could not send welcome email: That address cannot get email." in text
    assert ".." not in text
    assert "Welcome email sent" not in resp.content.decode()


@pytest.mark.story("U1353")
@override_settings(MAIL_ENABLED=False)
def test_failed_welcome_has_no_double_period(club, club_admin, login):
    resp = _welcome_post(login, club, club_admin, "f@example.com")
    text = _page_text(resp)
    assert "Could not send welcome email:" in text
    assert ".." not in text
    assert "Temporary password shown below." in text


@pytest.mark.story("U1353")
def test_welcome_refusal_reasons(club, settings, monkeypatch):
    from accounts.views import people

    assert people.welcome_refusal_reason(club, "a@example.com") == "The email was not sent"
    settings.DEMO_MODE = True
    assert "demo" in people.welcome_refusal_reason(club, "a@example.com")
    settings.DEMO_MODE = False
    monkeypatch.setattr(people, "blocked_feature", lambda kind, club: "mail")
    assert "switched off" in people.welcome_refusal_reason(club, "a@example.com")

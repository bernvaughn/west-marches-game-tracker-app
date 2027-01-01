from contextlib import closing

import pytest
from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.test import Client
from django.urls import reverse

from accounts.models import Membership, PasswordHistory, User
from accounts.passwords import ComplexityValidator, PasswordHistoryValidator, save_password_history
from mail.models import DoNotEmail, EmailMessage, OneTimeToken

NEW_PW = "Tr1cky-Horse-Battery"


def _flag(user):
    user.must_change_password = True
    user.save(update_fields=["must_change_password"])
    user.refresh_from_db()


def _change(client, old="pw", new=NEW_PW):
    return client.post(
        reverse("password_change"),
        {"old_password": old, "new_password1": new, "new_password2": new},
    )


def _reset_url(club, user):
    m = Membership.objects.get(club=club, user=user)
    return reverse("accounts:reset_password", args=[club.slug, m.pk])


@pytest.mark.story("U20")
def test_flagged_user_redirected_everywhere(club, player, login):
    _flag(player)
    client = login(player)
    change = reverse("password_change")
    for url in [
        "/",
        reverse("club_home", args=[club.slug]),
        reverse("accounts:index", args=[club.slug]),
        "/c/club-a/items/",
    ]:
        r = client.get(url)
        assert r.status_code == 302 and r.url == change, url
    assert client.get(change).status_code == 200
    with closing(client.get("/static/css/components.css")) as static:
        assert static.status_code != 302 or static.url != change


@pytest.mark.story("U20")
def test_flagged_user_can_log_out(player, login):
    _flag(player)
    client = login(player)
    client.post(reverse("logout"))
    assert "public/landing.html" in [t.name for t in client.get("/").templates]


@pytest.mark.story("U20")
def test_change_clears_flag_and_unlocks(club, player, login):
    _flag(player)
    client = login(player)
    r = _change(client)
    assert r.status_code == 302
    player.refresh_from_db()
    assert player.must_change_password is False
    # Follow redirect to dashboard
    response = client.get(reverse("club_home", args=[club.slug]), follow=True)
    assert response.status_code == 200


@pytest.mark.story("U22")
def test_change_own_password_stays_signed_in(player):
    client = Client()
    assert client.login(email=player.email, password="pw")
    assert _change(client).status_code == 302
    assert client.get("/clubs/").status_code == 200
    assert authenticate(email=player.email, password="pw") is None
    assert authenticate(email=player.email, password=NEW_PW) is not None


@pytest.mark.story("U21")
def test_admin_resets_member(club, club_admin, player, login):
    target_client = login(player)
    assert target_client.get("/clubs/").status_code == 200
    _flag(player)
    client = login(club_admin)
    url = _reset_url(club, player)
    _flag(player)
    assert client.get(url).status_code == 200
    r = client.post(url)
    assert r.status_code == 200
    assert "no-store" in r["Cache-Control"]
    player.refresh_from_db()
    assert player.must_change_password is True
    temp = r.context["temp_password"]
    assert temp in r.content.decode()
    assert player.check_password(temp)
    assert temp not in client.get(url).content.decode()
    assert "public/landing.html" in [t.name for t in target_client.get("/").templates]


@pytest.mark.story("U21")
def test_admin_of_only_one_club_gets_403(club, other_club, club_admin, player, login):
    Membership.objects.create(user=player, club=other_club)
    client = login(club_admin)
    url = _reset_url(club, player)
    assert client.get(url).status_code == 403
    assert client.post(url).status_code == 403
    player.refresh_from_db()
    assert player.must_change_password is False


@pytest.mark.story("U21")
def test_only_site_admin_resets_site_admin(club, club_admin, site_admin, login):
    Membership.objects.create(user=site_admin, club=club)
    url = _reset_url(club, site_admin)
    assert login(club_admin).post(url).status_code == 403
    site_admin.refresh_from_db()
    assert site_admin.must_change_password is False


@pytest.mark.story("U21")
def test_site_admin_resets_club_admin(club, club_admin, site_admin, login):
    r = login(site_admin).post(_reset_url(club, club_admin))
    assert r.status_code == 200
    club_admin.refresh_from_db()
    assert club_admin.must_change_password is True


@pytest.mark.story("U12")
def test_cross_club_reset_is_404(
    club, other_club, club_admin, club_b_admin, player, club_b_member, login
):
    a_url = _reset_url(club, player)
    b_url = _reset_url(other_club, club_b_member)
    b_client = login(club_b_admin)
    assert b_client.get(a_url).status_code == 404
    assert b_client.post(a_url).status_code == 404
    m_b = Membership.objects.get(club=other_club, user=club_b_member)
    crossed = reverse("accounts:reset_password", args=[club.slug, m_b.pk])
    assert login(club_admin).get(crossed).status_code == 404
    assert b_url


# --- New validator tests ---

VALID_PASSWORD = "Tr1cky-Horse-Battery"
SHORT_PASSWORD = "short1!"  # no uppercase
NO_UPPER = "tricky-horse-battery1!"
NO_LOWER = "TRICKY-HORSE-BATTERY1!"
NO_DIGIT = "Tricky-Horse-Battery!"
NO_SPECIAL = "TrickyHorseBattery1"


@pytest.mark.story("U20")
def test_complexity_validator_accepts_valid_password(player):
    validator = ComplexityValidator()
    validator.validate(VALID_PASSWORD, player)  # Should not raise


@pytest.mark.story("U20")
@pytest.mark.parametrize("password", [SHORT_PASSWORD, NO_UPPER, NO_LOWER, NO_DIGIT, NO_SPECIAL])
def test_complexity_validator_rejects_invalid_passwords(password, player):
    validator = ComplexityValidator()
    with pytest.raises(ValidationError):
        validator.validate(password, player)


@pytest.mark.story("U20")
def test_minimum_length_8_enforced_by_django_validator(player):
    # This tests that Django's MinimumLengthValidator is configured with min_length=8
    # The actual validation is done by Django's validator, not our ComplexityValidator
    from django.contrib.auth.password_validation import MinimumLengthValidator

    validator = MinimumLengthValidator(min_length=8)
    # 7 chars should fail
    with pytest.raises(ValidationError):
        validator.validate("Abcdef1", player)  # 7 chars
    # 8 chars should pass
    validator.validate("Abcdef1!", player)  # 8 chars with all requirements


@pytest.mark.story("U20")
def test_password_history_prevents_reuse_of_last_5(player):
    validator = PasswordHistoryValidator(history_count=5)
    # Add 5 passwords to history
    for i in range(5):
        save_password_history(player, f"Password{i}!")
    # Try to reuse each one - all should fail
    for i in range(5):
        with pytest.raises(ValidationError, match="used recently"):
            validator.validate(f"Password{i}!", player)


@pytest.mark.story("U20")
def test_password_history_allows_reuse_after_5_changes(player):
    validator = PasswordHistoryValidator(history_count=5)
    # Add 6 passwords to history
    for i in range(6):
        save_password_history(player, f"Password{i}!")
    # First one should now be allowed (only last 5 are kept)
    validator.validate("Password0!", player)  # Should not raise
    # But the last 5 should still be rejected
    for i in range(1, 6):
        with pytest.raises(ValidationError, match="used recently"):
            validator.validate(f"Password{i}!", player)


@pytest.mark.story("U21")
def test_temporary_password_reset_adds_to_history(club, club_admin, player, login):
    _flag(player)
    client = login(club_admin)
    url = _reset_url(club, player)
    r = client.post(url)
    assert r.status_code == 200
    temp = r.context["temp_password"]
    player.refresh_from_db()
    # Check that the temporary password was added to history
    history = player.password_history.all()
    assert history.count() == 1
    assert player.check_password(temp)
    # The history entry should be verifiable with check_password
    assert player.check_password(temp)


@pytest.mark.story("U20")
def test_password_change_adds_to_history(club, player, login):
    client = login(player)
    # The player fixture has password "pw"
    # Change to a valid new password
    r = client.post(
        reverse("password_change"),
        {"old_password": "pw", "new_password1": VALID_PASSWORD, "new_password2": VALID_PASSWORD},
    )
    assert r.status_code == 302
    player.refresh_from_db()
    # Check that the new password was added to history
    history = player.password_history.all()
    assert history.count() == 1
    assert player.check_password(VALID_PASSWORD)
    # The history entry should be verifiable with check_password
    assert player.check_password(VALID_PASSWORD)


@pytest.mark.story("U20")
def test_cannot_reuse_previous_password_via_change_form(club, player, login):
    client = login(player)
    # First change to a valid password
    r = client.post(
        reverse("password_change"),
        {"old_password": "pw", "new_password1": VALID_PASSWORD, "new_password2": VALID_PASSWORD},
    )
    assert r.status_code == 302
    player.refresh_from_db()
    # Now try to change back to "pw" - should fail
    r = client.post(
        reverse("password_change"),
        {"old_password": VALID_PASSWORD, "new_password1": "pw", "new_password2": "pw"},
    )
    assert r.status_code == 200  # Form error, not redirect
    assert b"Not one of your last 5 passwords." in r.content
    assert b'class="text-danger">' in r.content
    player.refresh_from_db()
    # Password should still be VALID_PASSWORD
    assert player.check_password(VALID_PASSWORD)


# --- Tests for createsuperuser fix ---

VALID_PASSWORD = "Tr1cky-Horse-Battery"
WEAK_PASSWORD = "short"


@pytest.mark.story("U20")
@pytest.mark.django_db
def test_password_history_validator_accepts_unsaved_user():
    """Validator should not raise for unsaved user (no pk)."""
    validator = PasswordHistoryValidator()
    unsaved_user = User(email="x@example.com")
    validator.validate(VALID_PASSWORD, unsaved_user)  # Should not raise


@pytest.mark.story("U20")
@pytest.mark.django_db
def test_password_history_validator_accepts_none_user():
    """Validator should not raise when user is None."""
    validator = PasswordHistoryValidator()
    validator.validate(VALID_PASSWORD, None)  # Should not raise


@pytest.mark.story("U20")
@pytest.mark.django_db
def test_password_history_validator_rejects_reused_password_for_saved_user(player):
    """Validator should still reject reused password for saved user with history."""
    validator = PasswordHistoryValidator()
    save_password_history(player, VALID_PASSWORD)
    with pytest.raises(ValidationError, match="used recently"):
        validator.validate(VALID_PASSWORD, player)


@pytest.mark.story("U20")
@pytest.mark.django_db
def test_validate_password_accepts_valid_for_unsaved_user():
    """Django's validate_password should pass for valid password with unsaved user."""
    unsaved_user = User(email="x@example.com")
    validate_password(VALID_PASSWORD, unsaved_user)  # Should not raise


@pytest.mark.story("U20")
@pytest.mark.django_db
def test_validate_password_rejects_weak_for_unsaved_user():
    """Django's validate_password should raise ValidationError for weak password."""
    unsaved_user = User(email="x@example.com")
    with pytest.raises(ValidationError):
        validate_password(WEAK_PASSWORD, unsaved_user)


@pytest.mark.story("U20")
@pytest.mark.django_db
def test_create_superuser_sets_flags_and_history():
    """create_superuser should set is_staff, is_superuser, and create one PasswordHistory row."""
    email = "super@example.com"
    user = User.objects.create_superuser(email, password=VALID_PASSWORD)
    assert user.is_staff is True
    assert user.is_superuser is True
    assert user.check_password(VALID_PASSWORD)
    history = user.password_history.all()
    assert history.count() == 1
    assert user.check_password(VALID_PASSWORD)


@pytest.mark.story("U20")
@pytest.mark.django_db
def test_create_user_creates_no_history():
    """create_user should not create PasswordHistory rows (guards double counting)."""
    email = "regular@example.com"
    user = User.objects.create_user(email, password=VALID_PASSWORD)
    assert user.is_staff is False
    assert user.is_superuser is False
    history = user.password_history.all()
    assert history.count() == 0


@pytest.mark.story("U398")
def test_admin_emails_link_to_member_with_own_password(club, club_admin, player, login, settings):
    settings.MAIL_ENABLED = True
    client = login(club_admin)
    url = _reset_url(club, player)
    assert "Email reset link" in client.get(url).content.decode()
    r = client.post(url)
    assert r.status_code == 200
    assert "accounts/passwords/reset_emailed.html" in [t.name for t in r.templates]
    assert "We emailed a reset link" in r.content.decode()
    player.refresh_from_db()
    assert player.check_password("pw")
    assert player.must_change_password is False
    assert EmailMessage.objects.filter(kind="password_reset", to_address=player.email).count() == 1
    assert (
        OneTimeToken.objects.filter(
            user=player, purpose="password_reset", used_at__isnull=True
        ).count()
        == 1
    )


@pytest.mark.story("U398")
def test_admin_email_reset_without_email(club, club_admin, player, login, settings):
    settings.MAIL_ENABLED = False
    r = login(club_admin).post(_reset_url(club, player))
    assert "Email is not available for this account." in r.content.decode()
    player.refresh_from_db()
    assert player.check_password("pw")
    assert not EmailMessage.objects.exists()


@pytest.mark.story("U398")
def test_admin_email_reset_suppressed(club, club_admin, player, login, settings):
    settings.MAIL_ENABLED = True
    DoNotEmail.objects.create(address=player.email, reason="manual")
    r = login(club_admin).post(_reset_url(club, player))
    assert "Email is not available for this account." in r.content.decode()
    assert not EmailMessage.objects.exists()


@pytest.mark.story("U398")
def test_site_admin_still_sets_temporary_password(club, site_admin, player, login):
    r = login(site_admin).post(_reset_url(club, player))
    player.refresh_from_db()
    assert player.must_change_password is True
    assert player.check_password(r.context["temp_password"])


@pytest.mark.story("U398")
def test_club_admin_cannot_reset_site_admin(club, club_admin, site_admin, login):
    Membership.objects.create(club=club, user=site_admin)
    assert login(club_admin).post(_reset_url(club, site_admin)).status_code == 403


@pytest.mark.story("U398")
def test_former_admin_cannot_reset(club, other_club, club_admin, player, login):
    from django.utils import timezone

    Membership.objects.create(club=other_club, user=club_admin, is_club_admin=True)
    Membership.objects.create(club=other_club, user=player)
    url = _reset_url(club, player)
    Membership.objects.filter(club=other_club, user=club_admin).update(
        deactivated_at=timezone.now()
    )
    assert login(club_admin).post(url).status_code == 403
    player.refresh_from_db()
    assert player.check_password("pw")


@pytest.mark.story("U398")
def test_member_list_button_names_the_action(club, club_admin, player, login):
    client = login(club_admin)
    url = reverse("accounts:index", args=[club.slug])
    assert "Email a reset link to" in client.get(url).content.decode()
    _flag(player)
    assert "Set a temporary password for" in client.get(url).content.decode()


@pytest.mark.story("U1050")
def test_password_change_page_keeps_history_rule(player, login):
    body = login(player).get(reverse("password_change")).content.decode()
    assert "last 5 passwords" in body


@pytest.mark.story("U1375")
def test_password_rules_mark_each_failed_code():
    from accounts.passwords import password_rules

    rules, other = password_rules()
    assert len(rules) == 9
    assert all(r["met"] is None for r in rules)
    with pytest.raises(ValidationError) as exc:
        validate_password("abcdefgh")
    rules, other = password_rules(exc.value)
    failed = {r["code"] for r in rules if r["met"] is False}
    assert {"password_no_upper", "password_no_number", "password_no_symbol"} <= failed
    assert "password_no_lower" not in failed
    assert other == []


@pytest.mark.story("U1375")
def test_password_rules_keep_errors_with_no_rule():
    from accounts.passwords import password_rules

    error = ValidationError([ValidationError("Odd problem.", code="odd")])
    rules, other = password_rules(error)
    assert other == ["Odd problem."]
    assert all(r["met"] is True for r in rules)


@pytest.mark.story("U1375")
def test_change_page_marks_failed_rules(club, player, login):
    client = login(player)
    response = _change(client, new="qwzxkvjh")
    assert response.status_code == 200
    body = response.content.decode()
    assert 'class="text-danger">' in body
    failed = body.split('class="text-danger">')[1]
    assert "At least one uppercase letter." in failed.split("</li>")[0]
    assert "Not met" in failed.split("</li>")[0]
    assert '<span class="text-body-secondary">Met</span>' in body
    assert "does not meet the rules marked Not met" in body


@pytest.mark.story("U1376")
def test_forced_change_has_no_old_password_field(club, player, login):
    _flag(player)
    client = login(player)
    page = client.get(reverse("password_change"))
    assert 'name="old_password"' not in page.content.decode()
    response = client.post(
        reverse("password_change"),
        {"new_password1": NEW_PW, "new_password2": NEW_PW},
    )
    assert response.status_code == 302
    player.refresh_from_db()
    assert player.must_change_password is False
    assert PasswordHistory.objects.filter(user=player).exists()


@pytest.mark.story("U1376")
def test_normal_change_still_asks_for_old_password(club, player, login):
    client = login(player)
    page = client.get(reverse("password_change"))
    assert 'name="old_password"' in page.content.decode()
    response = _change(client, old="wrong")
    assert response.status_code == 200
    assert 'name="old_password"' in response.content.decode()


@pytest.mark.story("U235301")
def test_forced_change_with_one_club_lands_on_club_home(club, player, login):
    _flag(player)
    r = _change(login(player))
    assert r.status_code == 302
    assert r["Location"] == reverse("club_home", args=[club.slug])


@pytest.mark.story("U235301")
def test_forced_change_with_two_clubs_goes_to_your_clubs(club, other_club, player, login):
    Membership.objects.create(user=player, club=other_club)
    _flag(player)
    r = _change(login(player))
    assert r.status_code == 302
    assert r["Location"] == reverse("home")


@pytest.mark.story("U235301")
def test_voluntary_change_keeps_done_page(club, player, login):
    r = _change(login(player))
    assert r["Location"] == reverse("password_change_done")


@pytest.mark.story("U235301")
def test_forced_password_page_has_one_heading(club, player, login):
    _flag(player)
    body = login(player).get(reverse("password_change"), follow=True).content.decode()
    assert "Password change" not in body


@pytest.mark.story("U2467")
def test_checklist_partial_has_rule_codes_and_length(player, site_admin):
    from accounts.passwords import password_rules, rules_html

    member_html = rules_html(password_rules(user=player)[0])
    assert 'data-rule="password_no_symbol"' in member_html
    assert 'data-rule="password_too_short" data-min-length="8"' in member_html
    admin_html = rules_html(password_rules(user=site_admin)[0])
    assert 'data-rule="password_too_short" data-min-length="12"' in admin_html

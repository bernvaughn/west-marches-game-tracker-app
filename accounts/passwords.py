import secrets
import string
from datetime import timedelta

from django.contrib.auth import password_validation
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.password_validation import MinimumLengthValidator
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from .models import Membership, PasswordHistory, User, WhitelistEntry
from .plan_limits import require_room

TEMPORARY_PASSWORD_TTL = timedelta(days=7)


def generate_temporary_password():
    return secrets.token_urlsafe(9)


def temporary_password_expired(user, now=None):
    """True when the user still has a temporary password and its 7 days are over."""
    if not user.must_change_password or user.temporary_password_expires_at is None:
        return False
    return (now or timezone.now()) >= user.temporary_password_expires_at


def discard_temporary_password(user):
    """Drop a temporary password that nobody saw. The person signs in by link."""
    user._mail_skip_password_notice = True  # no "password changed" email for a new person
    user.set_unusable_password()
    user.temporary_password_expires_at = None
    user.save(update_fields=["password", "temporary_password_expires_at"])


def set_temporary_password(user):
    """Set a new random password and force a change. Signs the user out everywhere."""
    password = generate_temporary_password()
    user.set_password(password)
    user.must_change_password = True
    user.temporary_password_expires_at = timezone.now() + TEMPORARY_PASSWORD_TTL
    user.save()
    return password


def get_or_create_member(
    club, email, display_name="", *, is_club_admin=False, is_game_master=False
):
    """Return (membership, temporary_password_or_None)."""
    email = email.strip().lower()
    with transaction.atomic():
        temp = None
        user = User.objects.filter(email__iexact=email).first()
        if user is None or not Membership.objects.current().filter(user=user, club=club).exists():
            require_room(club, "players")
        if user is None:
            temp = generate_temporary_password()
            user = User.objects.create_user(
                email,
                password=temp,
                display_name=display_name,
                must_change_password=True,
                temporary_password_expires_at=timezone.now() + TEMPORARY_PASSWORD_TTL,
            )
        membership, _ = Membership.objects.get_or_create(
            user=user,
            club=club,
            defaults={"is_club_admin": is_club_admin, "is_game_master": is_game_master},
        )
        if membership.deactivated_at is not None:
            membership.reactivate()
            membership.is_club_admin = is_club_admin
            membership.is_game_master = is_game_master
            membership.save(update_fields=["is_club_admin", "is_game_master"])
        WhitelistEntry.objects.get_or_create(club=club, email=email)
    return membership, temp


class SiteAdminMinimumLengthValidator(MinimumLengthValidator):
    """Minimum length that is longer for site admins."""

    def __init__(self, min_length=8, site_admin_min_length=12):
        super().__init__(min_length=min_length)
        self.site_admin_min_length = site_admin_min_length

    def length_for(self, user=None):
        if user is not None and getattr(user, "is_superuser", False):
            return self.site_admin_min_length
        return self.min_length

    def validate(self, password, user=None):
        n = self.length_for(user)
        if len(password) < n:
            raise ValidationError(
                _("This password is too short. It must contain at least %(min_length)d characters.")
                % {"min_length": n},
                code="password_too_short",
                params={"min_length": n},
            )

    def get_help_text(self):
        return _("Your password must contain at least %(min_length)d characters.") % {
            "min_length": self.min_length
        }


class ComplexityValidator:
    """Validate password complexity requirements.

    Requires at least:
    - 1 uppercase letter
    - 1 lowercase letter
    - 1 digit
    - 1 special character
    """

    def __init__(self):
        self.special_chars = set(string.punctuation)

    def validate(self, password, user=None):
        errors = []
        if not any(c.isupper() for c in password):
            errors.append(
                ValidationError(
                    _("Password must contain at least one uppercase letter."),
                    code="password_no_upper",
                )
            )
        if not any(c.islower() for c in password):
            errors.append(
                ValidationError(
                    _("Password must contain at least one lowercase letter."),
                    code="password_no_lower",
                )
            )
        if not any(c.isdigit() for c in password):
            errors.append(
                ValidationError(
                    _("Password must contain at least one number."), code="password_no_number"
                )
            )
        if not any(c in self.special_chars for c in password):
            errors.append(
                ValidationError(
                    _("Password must contain at least one special character."),
                    code="password_no_symbol",
                )
            )
        if errors:
            raise ValidationError(errors)

    def get_help_text(self):
        return _(
            "Password must contain at least one uppercase letter, one lowercase letter,"
            " one number, and one special character."
        )


class PasswordHistoryValidator:
    """Validate that the new password hasn't been used in the last 5 passwords."""

    def __init__(self, history_count=5):
        self.history_count = history_count

    def validate(self, password, user=None):
        if user is None or user.pk is None:
            return
        recent = PasswordHistory.objects.filter(user=user).order_by("-created")[
            : self.history_count
        ]
        for entry in recent:
            if check_password(password, entry.password_hash):
                raise ValidationError(
                    _("This password has been used recently. Please choose a different password."),
                    code="password_reused",
                )

    def get_help_text(self):
        return _("Password cannot be any of your last 5 passwords.")


def save_password_history(user, password):
    """Save a password to the user's history, keeping only the last 5."""
    PasswordHistory.objects.create(user=user, password_hash=make_password(password))
    # Keep only the last 5 entries
    ids_to_keep = list(
        PasswordHistory.objects.filter(user=user)
        .order_by("-created")
        .values_list("pk", flat=True)[:5]
    )
    PasswordHistory.objects.filter(user=user).exclude(pk__in=ids_to_keep).delete()


RULES_FAILED_MESSAGE = "Your password does not meet the rules marked Not met."


def _rules_for_validator(validator, user=None):
    """Return (code, text[, extra]) tuples for one validator, in display order."""
    name = type(validator).__name__
    if name == "UserAttributeSimilarityValidator":
        return [("password_too_similar", _("Not too close to your email or name."))]
    if isinstance(validator, MinimumLengthValidator):
        n = validator.length_for(user) if hasattr(validator, "length_for") else validator.min_length
        return [
            ("password_too_short", _("At least %(n)d characters.") % {"n": n}, {"min_length": n})
        ]
    if name == "CommonPasswordValidator":
        return [("password_too_common", _("Not a common password."))]
    if name == "NumericPasswordValidator":
        return [("password_entirely_numeric", _("Not only numbers."))]
    if isinstance(validator, ComplexityValidator):
        return [
            ("password_no_upper", _("At least one uppercase letter.")),
            ("password_no_lower", _("At least one lowercase letter.")),
            ("password_no_number", _("At least one number.")),
            ("password_no_symbol", _("At least one special character.")),
        ]
    if isinstance(validator, PasswordHistoryValidator):
        return [
            (
                "password_reused",
                _("Not one of your last %(n)d passwords.") % {"n": validator.history_count},
            )
        ]
    return []


def password_rules(error=None, validators=None, user=None):
    """Return (rules, other_messages) for the password checklist.

    Each rule is a dict with `code`, `text` and `met`. `met` is None before a
    submit, else True or False. `error` is the ValidationError from a failed
    check. Messages of errors that match no rule come back in `other_messages`.
    """
    if validators is None:
        validators = password_validation.get_default_password_validators()
    rules = []
    for validator in validators:
        for code, text, *extra in _rules_for_validator(validator, user):
            rules.append({"code": code, "text": text, "met": None, **(extra[0] if extra else {})})
    other_messages = []
    if error is not None:
        failed = set()
        known = {r["code"] for r in rules}
        for item in error.error_list:
            if item.code in known:
                failed.add(item.code)
            else:
                other_messages.extend(item.messages)
        for rule in rules:
            rule["met"] = rule["code"] not in failed
        other_messages = list(dict.fromkeys(other_messages))
    return rules, other_messages


def check_password_rules(password, user=None, validators=None):
    """Run the validators on a submitted password. Return (rules, other_messages, failed)."""
    error = None
    try:
        password_validation.validate_password(password, user, validators)
    except ValidationError as exc:
        error = exc
    rules, other = password_rules(error, validators, user)
    return rules, other, error is not None


def rules_failed_message(other_messages=()):
    """The one summary line shown when a password fails the rules."""
    return " ".join([RULES_FAILED_MESSAGE, *other_messages])


def rules_html(rules):
    """Render the checklist partial to safe HTML for a form field's help text."""
    from django.template.loader import render_to_string

    return render_to_string("components/password_rules.html", {"rules": rules})

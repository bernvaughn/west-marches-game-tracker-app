"""Prepare spare sandbox clubs ahead of time (U343)."""

import io
import logging
import secrets

from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts.demo import DEMO_LOGINS
from accounts.models import Club, Membership, User, WhitelistEntry
from agent_access.models import AgentConnection
from agent_access.tokens import hash_secret
from mail.models import ClubMailSettings
from quests.models import Quest
from sandbox import conf
from sandbox.models import DemoSandbox

logger = logging.getLogger(__name__)

SEED_VERSION = 1
SANDBOX_DOMAIN = "sandbox.invalid"
KEEP_QUESTS = ("Maps for the Cartographer", "Torches for the Watch")
DISABLED_FEATURES = ["map", "sessions", "stats", "newsletter", "graveyard"]


def _sandbox_email(email, token):
    return f"{email.split('@')[0]}-{token}@{SANDBOX_DOMAIN}"


def _free_slot():
    taken = set(DemoSandbox.objects.values_list("slot", flat=True))
    for slot in range(1, conf.max_sandboxes() + 1):
        if slot not in taken:
            return slot
    return None


def prepare_spare():
    """Seed one spare sandbox. Return it, or None when no slot is free."""
    if not conf.demo_mode():
        raise RuntimeError("Demo mode is off.")
    try:
        with transaction.atomic():
            return _prepare()
    except IntegrityError:
        logger.warning("Demo slot race while preparing a spare; skipping.")
        return None


def _prepare():
    slot = _free_slot()
    if slot is None:
        return None
    emails = [email for email, _ in DEMO_LOGINS]
    if Club.objects.filter(slug="demo").exists() or User.objects.filter(email__in=emails).exists():
        raise RuntimeError("Demo club or demo users already exist; refusing to seed.")
    call_command("seed_demo", unusable_passwords=True, no_site_admin=True, stdout=io.StringIO())
    club = Club.objects.get(slug="demo")
    token = secrets.token_hex(8)

    for user in User.objects.filter(email__in=emails):
        user.email = _sandbox_email(user.email, token)
        user.save(update_fields=["email"])
    for mail_settings in ClubMailSettings.objects.filter(club=club).exclude(contact_email=""):
        mail_settings.contact_email = _sandbox_email(mail_settings.contact_email, token)
        mail_settings.save(update_fields=["contact_email"])
    for entry in WhitelistEntry.objects.filter(club=club):
        entry.email = _sandbox_email(entry.email, token)
        entry.save(update_fields=["email"])

    # The demo agent token is public; replace it and revoke the connection.
    AgentConnection.objects.filter(club=club).update(
        token_hash=hash_secret(secrets.token_urlsafe(32)), revoked_at=timezone.now()
    )

    club.slug = f"s{slot}-{token}"
    club.disabled_features = list(DISABLED_FEATURES)
    club.save(update_fields=["slug", "disabled_features"])

    Quest.objects.filter(club=club).exclude(name__in=KEEP_QUESTS).delete()

    visitor = User.objects.create_user(
        f"visitor-{token}@{SANDBOX_DOMAIN}",
        password=None,
        display_name="Visitor",
        must_change_password=False,
    )
    Membership.objects.create(user=visitor, club=club)
    return DemoSandbox.objects.create(
        slot=slot, club=club, visitor=visitor, seed_version=SEED_VERSION
    )

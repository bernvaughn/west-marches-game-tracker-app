"""Claim a prepared demo sandbox for a visitor (U340, U341)."""

import hashlib
import hmac
from dataclasses import dataclass
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import login
from django.db import transaction
from django.utils import timezone

from accounts.ratelimit import client_limit_key
from sandbox import conf
from sandbox.models import DemoIpClaim, DemoSandbox

CLAIMED = "claimed"
EXISTING = "existing"
FULL = "full"
IP_LIMITED = "ip_limited"

FULL_RETRY_SECONDS = 60
MIN_RETRY_SECONDS = 60
WINDOW = timedelta(hours=24)
BACKEND = "django.contrib.auth.backends.ModelBackend"


@dataclass(frozen=True)
class ClaimResult:
    outcome: str
    sandbox: DemoSandbox | None = None
    retry_after: int | None = None


def hash_ip(ip):
    """Return a salted SHA-256 (HMAC keyed with SECRET_KEY) of a client IP."""
    return hmac.new(settings.SECRET_KEY.encode(), ip.encode(), hashlib.sha256).hexdigest()


def claim_sandbox(request):
    """Give the visitor a sandbox. Return a ClaimResult.

    The count, the compare-and-set UPDATE, the claim row and the login share one
    transaction. SQLite runs in IMMEDIATE mode, so claims are serialized.
    """
    if not conf.demo_mode():
        raise RuntimeError("Demo mode is off.")
    now = timezone.now()
    current = DemoSandbox.objects.for_user(request.user)
    if current is not None and not current.is_expired(now):
        return ClaimResult(EXISTING, current)

    ip = hash_ip(client_limit_key(request))
    with transaction.atomic():
        recent = list(
            DemoIpClaim.objects.filter(ip_hash=ip, created_at__gte=now - WINDOW)
            .order_by("created_at")
            .values_list("created_at", flat=True)
        )
        if len(recent) >= conf.claims_per_ip_per_day():
            wait = int((recent[0] + WINDOW - now).total_seconds())
            return ClaimResult(IP_LIMITED, retry_after=max(wait, MIN_RETRY_SECONDS))

        spares = DemoSandbox.objects.filter(claimed_at__isnull=True, ended_at__isnull=True)
        won = None
        for pk in list(spares.order_by("slot").values_list("pk", flat=True)):
            updated = DemoSandbox.objects.filter(pk=pk, claimed_at__isnull=True).update(
                claimed_at=now, last_seen_at=now, ip_hash=ip
            )
            if updated == 1:
                won = pk
                break
        if won is None:
            return ClaimResult(FULL, retry_after=FULL_RETRY_SECONDS)

        DemoIpClaim.objects.create(ip_hash=ip, created_at=now)
        sandbox = DemoSandbox.objects.select_related("club", "visitor").get(pk=won)
        login(request, sandbox.visitor, backend=BACKEND)
    return ClaimResult(CLAIMED, sandbox)

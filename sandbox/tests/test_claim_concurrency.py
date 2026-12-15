import random
import threading
import time
import uuid

import pytest
from django.contrib.auth.models import AnonymousUser
from django.contrib.sessions.middleware import SessionMiddleware
from django.db import OperationalError, connection
from django.test import RequestFactory, override_settings

from accounts.models import Club, User
from sandbox.claim import CLAIMED, FULL, claim_sandbox
from sandbox.models import DemoIpClaim, DemoSandbox

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.story("U341")]

THREADS = 20


def _spare(slot):
    tag = uuid.uuid4().hex[:8]
    club = Club.objects.create(name=f"Demo {tag}", slug=f"demo-{tag}")
    visitor = User.objects.create_user(f"v{tag}@example.com", password="pw", display_name="V")
    return DemoSandbox.objects.create(slot=slot, club=club, visitor=visitor)


def _request(ip):
    request = RequestFactory().post("/demo/start/", REMOTE_ADDR=ip)
    SessionMiddleware(lambda r: None).process_request(request)
    request.user = AnonymousUser()
    return request


def _claim_with_retry(ip):
    """Claim, retrying when the test database reports a table lock.

    The test database is shared-cache in-memory SQLite. Threads there get
    "database table is locked" and busy_timeout does not apply. Production uses a
    file database with WAL, so claim_sandbox itself has no retry.
    """
    for _ in range(200):
        try:
            return claim_sandbox(_request(ip))
        except OperationalError as exc:
            if "locked" not in str(exc):
                raise
            time.sleep(random.uniform(0.001, 0.02))
    raise AssertionError("database stayed locked")


@pytest.mark.parametrize("spares", [10, 3])
def test_parallel_claims_never_exceed_spares(spares):
    for slot in range(1, spares + 1):
        _spare(slot)
    barrier = threading.Barrier(THREADS)
    results = []
    errors = []

    def worker(index):
        try:
            barrier.wait()
            results.append(_claim_with_retry(f"10.1.0.{index}"))
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)
        finally:
            connection.close()

    with override_settings(DEMO_MODE=True):
        threads = [threading.Thread(target=worker, args=(i,)) for i in range(THREADS)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

    assert errors == []
    claimed = [r for r in results if r.outcome == CLAIMED]
    assert len(claimed) == spares
    assert len({r.sandbox.pk for r in claimed}) == spares
    assert all(r.outcome == FULL for r in results if r.outcome != CLAIMED)
    assert len(results) == THREADS
    assert DemoSandbox.objects.filter(claimed_at__isnull=False).count() == spares
    assert DemoIpClaim.objects.count() == spares

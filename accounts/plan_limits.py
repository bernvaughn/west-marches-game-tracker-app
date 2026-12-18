"""Read-only plan rules: what a club may hold and how many clubs an owner may have."""

from dataclasses import dataclass

from django.conf import settings

from config import plans

CLUB_RESOURCES = plans.CLUB_RESOURCES


@dataclass(frozen=True)
class Check:
    ok: bool
    resource: str
    used: int
    limit: int | None
    plan: str
    message: str = ""


class LimitReached(Exception):
    def __init__(self, check):
        self.check = check
        self.message = check.message
        super().__init__(check.message)


def _unlimited_site():
    return bool(getattr(settings, "DEMO_MODE", False))


def effective_plan(club):
    """The plan that governs a club. Sandbox, ownerless clubs and DEMO_MODE are Unlimited."""
    from sandbox.models import DemoSandbox

    if _unlimited_site() or club.owner_id is None:
        return plans.UNLIMITED
    cached = club.__dict__.get("_effective_plan")
    if cached and cached[0] == club.owner_id:
        return cached[1]
    if DemoSandbox.objects.filter(club_id=club.pk).exists():
        plan = plans.UNLIMITED
    else:
        plan = club.owner.plan
    club.__dict__["_effective_plan"] = (club.owner_id, plan)
    return plan


def plan_for_user(user):
    return plans.UNLIMITED if _unlimited_site() else user.plan


def owned_club_count(user):
    """Clubs an owner holds. Archived clubs count. Sandbox clubs never do."""
    from accounts.models import Club

    return Club.objects.filter(owner=user, demo_sandbox__isnull=True).count()


def usage(club):
    from accounts.models import Membership
    from downtime.models import DowntimeAction
    from items.models import Item
    from player_characters.models import Character
    from quests.models import Quest
    from shops.models import Shop

    return {
        "players": Membership.objects.current().filter(club=club).count(),
        "characters": Character.objects.for_club(club).living().not_archived().count(),
        "items": Item.objects.filter(club=club, retired=False).count(),
        "town": (
            Shop.objects.filter(club=club).count()
            + DowntimeAction.objects.filter(club=club).count()
            + Quest.objects.filter(club=club).count()
        ),
    }


def _plural(resource, count):
    singular, many = plans.RESOURCE_LABELS[resource]
    return singular if count == 1 else many


def _limit_text(plan, limit, resource):
    return f"the {plans.PLAN_NAMES[plan]} plan's limit of {limit:,} {_plural(resource, limit)}"


def _check(subject, plan, resource, used, n):
    limit = plans.LIMITS[plan][resource]
    if limit is None or used + n <= limit:
        return Check(True, resource, used, limit, plan)
    verb = "have" if subject == "You" else "has"
    message = f"{subject} {verb} reached {_limit_text(plan, limit, resource)}."
    return Check(False, resource, used, limit, plan, message)


def can_add(club, resource, n=1):
    if resource not in CLUB_RESOURCES:
        raise ValueError(f"Unknown club resource: {resource}")
    plan = effective_plan(club)
    if plans.LIMITS[plan][resource] is None:
        return Check(True, resource, 0, None, plan)
    return _check(club.name, plan, resource, usage(club)[resource], n)


def require_room(club, resource, n=1):
    check = can_add(club, resource, n)
    if not check.ok:
        raise LimitReached(check)
    return check


def can_own_another_club(user):
    plan = plan_for_user(user)
    if plans.LIMITS[plan]["clubs"] is None:
        return Check(True, "clubs", 0, None, plan)
    return _check("You", plan, "clubs", owned_club_count(user), 1)


def require_club_room(user):
    check = can_own_another_club(user)
    if not check.ok:
        raise LimitReached(check)
    return check


def smallest_fitting_plan(club):
    """The first of Free, Plus and Max whose limits hold the club today, or None."""
    used = usage(club)
    for plan in (plans.FREE, plans.PLUS, plans.MAX):
        limits = plans.LIMITS[plan]
        if all(limits[resource] is None or used[resource] <= limits[resource] for resource in used):
            return plan
    return None


def plan_allows(club, key):
    """True when the plan allows a feature. Keys that no plan gates always pass."""
    if key not in plans.PLAN_FEATURES:
        return True
    return key in plans.FEATURES[effective_plan(club)]


def needs_plus_message(feature_label):
    return f"{feature_label} needs the {plans.PLAN_NAMES[plans.PLUS]} plan."

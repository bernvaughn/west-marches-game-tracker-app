"""Registry of "things waiting for you" shown in the navbar (U26 adds providers).

A provider is a callable `provider(request)` returning `(label, count, url)` or None.
"""

from typing import NamedTuple

from accounts.features import feature_enabled


class Approval(NamedTuple):
    label: str
    count: int
    url: str


# Each entry: (provider_callable, feature_key_or_None)
_providers = []


def register(provider, feature=None):
    if provider not in [p for p, _ in _providers]:
        _providers.append((provider, feature))
    return provider


def pending_approvals(request):
    user = getattr(request, "user", None)
    if getattr(request, "club", None) is None or user is None or not user.is_authenticated:
        return []
    club = request.club
    items = []
    for provider, feature in list(_providers):
        if feature is not None and not feature_enabled(club, feature):
            continue
        result = provider(request)
        if result is None:
            continue
        item = Approval(*result)
        if item.count > 0:
            items.append(item)
    return items


def context_processor(request):
    items = pending_approvals(request)
    return {"approvals": items, "approvals_total": sum(i.count for i in items)}

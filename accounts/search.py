"""Club-scoped Ctrl+K search for characters, items, shops, quests and people.

Each search function reuses the queryset and visibility rule that its list
page already uses; no visibility rule is copied here, they are imported.
"""

from django.db.models import Q
from django.db.models.functions import Lower
from django.urls import reverse
from django.utils import timezone
from django.utils.http import urlencode

from accounts.features import url_enabled
from accounts.models import Membership
from accounts.permissions import can_see_email, is_club_admin, is_game_master
from items.models import Item
from player_characters.models import Character
from quests.models import Quest
from shops.models import Shop
from shops.services import is_open, open_shops

MIN_LENGTH = 2
PER_KIND = 5
MAX_QUERY = 100

KINDS = ("character", "item", "shop", "quest", "person")

KIND_LABELS = {
    "character": "Characters",
    "item": "Items",
    "shop": "Shops",
    "quest": "Quests",
    "person": "People",
}

# URL name of each kind's results, used to skip a kind whose club feature is off.
KIND_URL = {
    "character": "characters:detail",
    "item": "items:detail",
    "shop": "shops:detail",
    "quest": "quests:detail",
    "person": "accounts:index",
}

# (label format, url name, words that pick this action), in display order.
CHARACTER_ACTIONS = (
    ("Open {name}'s sheet", "characters:detail", ("open", "sheet")),
    ("Award loot to {name}", "characters:adjust", ("award", "loot", "adjust")),
    ("Give downtime points to {name}", "downtime:points_award", ("give", "points", "downtime")),
)
ACTION_WORDS = frozenset(w for _, _, words in CHARACTER_ACTIONS for w in words)


def _result(kind, label, detail, url):
    return {"kind": kind, "label": label, "detail": detail, "url": url}


def _roles(membership):
    """Role badges as shown on the people page."""
    roles = []
    if membership.is_club_admin:
        roles.append("Club admin")
    if membership.is_game_master:
        roles.append("Game master")
    if not membership.is_club_admin and not membership.is_game_master:
        roles.append("Player")
    return roles


def split_action_word(q):
    """Split "award aria" into ("award", "aria"); (None, q) when no action word leads."""
    first, _, rest = q.partition(" ")
    rest = rest.strip()
    if first.lower() in ACTION_WORDS and len(rest) >= MIN_LENGTH:
        return first.lower(), rest
    return None, q


def character_actions(club, character, word=None):
    """Link-only actions for a character, narrowed by an action word when given."""
    actions = []
    for label, url_name, words in CHARACTER_ACTIONS:
        if word is not None and word not in words:
            continue
        if not url_enabled(club, url_name):
            continue
        if url_name == "downtime:points_award":
            url = reverse(url_name, args=[club.slug])
            url += "?" + urlencode({"character": character.pk})
        else:
            url = reverse(url_name, args=[club.slug, character.pk])
        actions.append({"label": label.format(name=character.name), "url": url})
    return actions


def search_characters(request, q):
    """Matches DirectoryView: not archived, plus present unless club admin."""
    club = request.club
    admin = is_club_admin(request.user, club)
    mine = getattr(request.membership, "pk", None)
    gm = is_game_master(request.user, club)
    can_act = admin or gm
    word, name = split_action_word(q) if can_act else (None, q)
    qs = (
        Character.objects.for_club(club)
        .not_archived()
        .select_related("owner__user")
        .filter(Q(name__icontains=name) | Q(name__icontains=q))
        .order_by(Lower("name"))
    )
    if not admin:
        qs = qs.present()
    results = []
    for c in qs[:PER_KIND]:
        if admin or gm or c.owner_id == mine:
            url = reverse("characters:detail", args=[club.slug, c.pk])
        else:
            url = reverse("characters:directory", args=[club.slug])
        result = _result("character", c.name, c.owner.user.display_name, url)
        if can_act:
            result["actions"] = character_actions(club, c, word)
        results.append(result)
    return results


def search_items(request, q):
    """Matches the item list: non-retired, matched by name only."""
    club = request.club
    qs = (
        Item.objects.for_club(club)
        .filter(retired=False, name__icontains=q)
        .order_by(Lower("name"))[:PER_KIND]
    )
    return [
        _result(
            "item",
            item.name,
            item.get_rarity_display(),
            reverse("items:detail", args=[club.slug, item.pk]),
        )
        for item in qs
    ]


def search_shops(request, q):
    """Club admins see every shop; everyone else sees the open shops."""
    club = request.club
    admin = is_club_admin(request.user, club)
    today = timezone.localdate()
    if admin:
        qs = Shop.objects.for_club(club).filter(name__icontains=q)
    else:
        qs = open_shops(club, today).filter(name__icontains=q)
    qs = qs.order_by(Lower("name"))[:PER_KIND]
    results = []
    for shop in qs:
        detail = "Closed" if admin and not is_open(shop, today) else ""
        results.append(
            _result("shop", shop.name, detail, reverse("shops:detail", args=[club.slug, shop.pk]))
        )
    return results


def search_quests(request, q):
    """Everyone sees live quests; club admins also see the rest, linked to edit."""
    club = request.club
    admin = is_club_admin(request.user, club)
    today = timezone.localdate()
    qs = Quest.objects.for_club(club).filter(name__icontains=q)
    if not admin:
        qs = qs.live_on(today)
    qs = qs.order_by(Lower("name"))[:PER_KIND]
    results = []
    for quest in qs:
        if quest.is_live_on(today):
            url = reverse("quests:detail", args=[club.slug, quest.pk])
            detail = ""
        else:
            url = reverse("quests:edit", args=[club.slug, quest.pk])
            detail = "Not live"
        results.append(_result("quest", quest.name, detail, url))
    return results


def search_people(request, q):
    """Matches the people page: current members, display name (and email for admins)."""
    club = request.club
    show_email = can_see_email(request.user, club)
    q_filter = Q(user__display_name__icontains=q)
    if show_email:
        q_filter |= Q(user__email__icontains=q)
    qs = (
        Membership.objects.current()
        .for_club(club)
        .select_related("user")
        .filter(q_filter)
        .order_by(Lower("user__display_name"), "user__email")[:PER_KIND]
    )
    results = []
    for m in qs:
        parts = list(_roles(m))
        if show_email and m.user.email:
            parts.append(m.user.email)
        results.append(
            _result(
                "person",
                m.user.display_name or (m.user.email if show_email else str(m.user)),
                " ".join(parts),
                reverse("accounts:index", args=[club.slug]),
            )
        )
    return results


_SEARCH_BY_KIND = {
    "character": search_characters,
    "item": search_items,
    "shop": search_shops,
    "quest": search_quests,
    "person": search_people,
}


def search_all(request, q):
    """All kinds in KINDS order, at most PER_KIND each. [] below MIN_LENGTH."""
    q = q.strip()[:MAX_QUERY]
    if len(q) < MIN_LENGTH:
        return []
    results = []
    for kind in KINDS:
        if not url_enabled(request.club, KIND_URL[kind]):
            continue
        results.extend(_SEARCH_BY_KIND[kind](request, q))
    return results

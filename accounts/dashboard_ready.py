"""Ready-for-the-next-session dashboard provider (story U173).

Builds a short to-do list of between-session tasks from helpers the other
dashboard cards already use, so the counts match the cards the player sees.

No new model is introduced and there is no per-item query: each row kind runs
at most one small done-evidence query. Results are cached on the request
because the dashboard view calls ``should_show`` then ``get_context``.
"""

from django.db.models import Count, Max, Prefetch, Q
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html

from accounts import hints
from accounts.dashboard_providers import BaseDashboardProvider
from accounts.features import enabled_features
from character_ac import unworn
from character_build import choices as build_choices
from character_build.build import choice_slots, load_build
from core.whats_new import badge, local_day, opened_on, since_day
from downtime import services as downtime_services
from downtime.models import DowntimeAction, DowntimePointEntry
from ledger.models import LedgerEntry
from ledger.services import available_items
from ledger.templatetags.coins import coins
from play_sessions.last_session import latest_ended_session
from play_sessions.models import Rumour
from play_sessions.upcoming import upcoming_sessions
from player_characters import describe_bonus, levelup, life, setup
from player_characters.classes import class_rows
from player_characters.junk import get_junk_summary
from player_characters.models import ABILITIES
from player_characters.player_shop import listed_rows
from player_characters.sheet import coin_summary, xp_progress
from quests.models import Quest, QuestRequirement
from rewards.todo import reward_rows
from shops.services import has_healing_potions
from starting_equipment.models import StartingEquipmentTemplate

_CACHE_ATTR = "_wm_ready_context_cache"


def _ac_worked(character):
    """Return True when the character works its AC out, so a blank hand number is fine."""
    from character_ac.models import CharacterAc

    return CharacterAc.objects.filter(
        character=character, method=CharacterAc.Method.WORKED
    ).exists()


def _next_session(club, now, membership):
    """The next non-cancelled upcoming session for the club, or None."""
    data = upcoming_sessions(club, now, membership, limit=3)
    for session in data["sessions"]:
        if not session["cancelled"]:
            return session
    return None


def _since_date(club, now):
    """The end of the most recent ended session, as a date, or None."""
    session = latest_ended_session(club, now)
    if session is None:
        return None
    end = session.ends_at or session.starts_at
    return end.date()


def ready_quests(club, character):
    """Live quests the character can turn in now (all requirements held)."""
    today = timezone.localdate()
    quests_qs = (
        Quest.objects.for_club(club)
        .prefetch_related(
            Prefetch("requirements", queryset=QuestRequirement.objects.select_related("item"))
        )
        .annotate(
            done=Count("completions", distinct=True),
            mine=Count("completions", filter=Q(completions__character=character), distinct=True),
        )
    )
    have = available_items(character)
    ready = []
    for q in quests_qs:
        if not q.is_live_on(today):
            continue
        if q.max_completions is not None and q.done >= q.max_completions:
            continue
        if q.max_per_character is not None and q.mine >= q.max_per_character:
            continue
        reqs = list(q.requirements.all())
        if reqs and all(have.get(r.item_id, 0) >= r.quantity for r in reqs):
            ready.append(q)
    return ready


def _quests_badge(quests, club, since, today):
    """One badge for the quests row: the soonest Ending, else New, else None."""
    ending = []
    new = None
    for q in quests:
        b = badge(opened_on(q, club), q.end_date, since, today)
        if b is None:
            continue
        if b.kind == "ending":
            ending.append((q.end_date, b))
        else:
            new = b
    if ending:
        return min(ending, key=lambda e: e[0])[1]
    return new


def affordable_downtime_actions(club, character):
    """Live downtime actions the character can pay for now."""
    today = timezone.localdate()
    balance = downtime_services.balance(character)
    live = DowntimeAction.objects.for_club(club).live_on(today).with_plain_entries()
    return [a for a in live if a.cost <= balance]


def _quests_done_since(character, since_date):
    """True when the character turned in a quest on/after since_date."""
    if since_date is None:
        return False
    from quests.models import QuestCompletion

    return QuestCompletion.objects.filter(character=character, date__gte=since_date).exists()


def _downtime_done_since(character, since_date):
    """True when the character spent downtime points on/after since_date."""
    if since_date is None:
        return False
    return DowntimePointEntry.objects.filter(
        character=character,
        kind=DowntimePointEntry.Kind.SPEND,
        date__gte=since_date,
    ).exists()


def _junk_done_since(character, since_date):
    """True when the character sold junk on/after since_date."""
    if since_date is None:
        return False
    return LedgerEntry.objects.filter(
        character=character, kind=LedgerEntry.Kind.SALE, date__gte=since_date
    ).exists()


def _hp_from_levels(character):
    """True when every class has a hit die, so max HP is worked out from levels."""
    rows = class_rows(character)
    return bool(rows) and all(
        r.character_class is not None and r.character_class.hit_die for r in rows
    )


def _unworn_gear_rows(club, character):
    """A row when the character holds armour or a shield and wears none."""
    gear = unworn.unworn_gear(character)
    if not gear:
        return []
    url = reverse("characters:detail", args=[club.slug, character.pk])
    return [
        {
            "key": "unworn_gear",
            "label": unworn.wear_label(gear),
            "detail": unworn.notice_text(gear),
            "url": url + "#sheet-notice-unworn-gear",
            "done": False,
        }
    ]


def _character_info_rows(character):
    """Build up to two rows nudging the player to fill in missing character info.

    Returns rows with ``done`` always False: they show while something is
    missing and disappear once filled in. They never appear as "done".
    """
    if not life.can_act(character):
        return []

    rows = []

    # 1. Choose your class, species and background
    missing_identity = []
    if not character.char_class:
        missing_identity.append("class")
    if not character.species:
        missing_identity.append("species")
    if not character.background:
        missing_identity.append("background")
    if missing_identity:
        rows.append(
            {
                "key": "info_identity",
                "label": "Choose your class, species and background",
                "detail": "Missing: " + ", ".join(missing_identity),
                "url": reverse("characters:edit", args=[character.club.slug, character.pk])
                + "#form-details",
                "done": False,
            }
        )

    # 2. Set your level, HP and AC
    missing_stats = []
    if character.level is None:
        missing_stats.append("level")
    if character.max_hp is None and not _hp_from_levels(character):
        missing_stats.append("HP")
    if character.armor_class is None and not _ac_worked(character):
        missing_stats.append("AC")
    if missing_stats:
        anchor = "#form-details" if character.level is None else "#form-combat"
        rows.append(
            {
                "key": "info_stats",
                "label": "Set your level, HP and AC",
                "detail": "Missing: " + ", ".join(missing_stats),
                "url": reverse("characters:edit", args=[character.club.slug, character.pk])
                + anchor,
                "done": False,
            }
        )

    # 3. Set your ability scores
    missing_abilities = [
        name for name, _abbr, _label in ABILITIES if getattr(character, name) is None
    ]
    if missing_abilities:
        rows.append(
            {
                "key": "info_abilities",
                "label": "Set your ability scores",
                "detail": "Missing: " + ", ".join(missing_abilities),
                "url": reverse(
                    "character_build:abilities", args=[character.club.slug, character.pk]
                ),
                "done": False,
            }
        )

    # 4. Write a short description, or ask for the rest of the identity
    described = bool(
        (character.description or "").strip() or (character.physical_description or "").strip()
    )
    no_pronouns = not (character.pronouns or "").strip()
    no_alignment = not (character.alignment or "").strip()
    edit_url = reverse("characters:edit", args=[character.club.slug, character.pk])
    if not described:
        also_missing = []
        if no_pronouns:
            also_missing.append("pronouns")
        if no_alignment:
            also_missing.append("alignment")
        detail = "Also: " + ", ".join(also_missing) if also_missing else None
        rows.append(
            {
                "key": "info_description",
                "label": "Write a short description",
                "detail": detail,
                "url": edit_url + "#form-description",
                "done": False,
            }
        )
    elif no_pronouns or no_alignment:
        if no_pronouns and no_alignment:
            label = "Add pronouns and alignment"
        elif no_pronouns:
            label = "Add pronouns"
        else:
            label = "Add alignment"
        rows.append(
            {
                "key": "info_pronouns",
                "label": label,
                "detail": None,
                "url": edit_url + ("#id_pronouns" if no_pronouns else "#id_alignment"),
                "done": False,
                "optional": True,
            }
        )

    return rows[:2]


def _level_choice_done_rows(club, character, since_date, build):
    """A done row after a level pick since the last session. Open choices are a step row."""
    if since_date is None or not any(
        slot.pick is not None and timezone.localdate(slot.pick.chosen_at) >= since_date
        for slot in choice_slots(character, build=build)
    ):
        return []
    open_slots, _waiting = build_choices.split_pending(character, build=build)
    if open_slots:
        return []
    return [
        {
            "key": "level_choices",
            "label": "Made your level choices",
            "detail": None,
            "url": reverse(
                "character_build:choices_deck", kwargs={"club_slug": club.slug, "pk": character.pk}
            ),
            "done": True,
        }
    ]


_LEVELUP_LABELS = {
    "level_choices": "Make your level choices",
    "hit_points": "Choose hit points",
    "spells": "Choose spells",
    "spell_swap": "Swap a spell",
}


def _levelup_rows(character, build):
    """One row for each open level-up step, from the same list the level-up run walks."""
    return [
        {
            "key": step.key,
            "label": _LEVELUP_LABELS.get(step.key, step.label),
            "detail": step.detail or None,
            "url": step.url,
            "done": False,
            "optional": step.optional,
            "top": True,
        }
        for step in levelup.steps(character, build=build)
        if not step.done
    ]


def _setup_row(club, character, build):
    """One row that takes a player back into guided setup."""
    progress = setup.progress(character, build=build)
    detail = progress.left_text.rstrip(".") if progress.left else "Ready to play"
    return {
        "key": "setup",
        "label": f"Finish setting up {character.name}",
        "detail": detail,
        "url": reverse(
            "characters:setup_next", kwargs={"club_slug": club.slug, "pk": character.pk}
        ),
        "done": False,
    }


def _rumour_rows(club, membership):
    """A row while open rumours exist; done once the member marks one."""
    counts = (
        Rumour.objects.for_club(club)
        .filter(closed=False)
        .aggregate(
            open=Count("pk", distinct=True),
            mine=Count("interests", filter=Q(interests__membership=membership), distinct=True),
            newest=Max("created"),
        )
    )
    if not counts["open"]:
        return []
    picked = counts["mine"] > 0
    if not picked:
        dismissed = hints.dismissed_at(membership, "todo:rumours")
        if dismissed is not None and counts["newest"] <= dismissed:
            return []
    n = counts["open"]
    row = {
        "key": "rumours",
        "label": "Picked a rumor to chase" if picked else "Pick a rumor to chase",
        "detail": None if picked else f"{n} open rumor{'s' if n != 1 else ''}",
        "url": reverse("play_sessions:rumour_board", kwargs={"club_slug": club.slug}),
        "done": picked,
    }
    if not picked:
        row["dismiss_key"] = "todo:rumours"
        row["dismiss_label"] = "Not now"
    return [row]


def _defers_rewards(request):
    """True on the full dashboard page, which loads the reward rows after the page."""
    match = getattr(request, "resolver_match", None)
    return getattr(match, "url_name", None) == "player_dashboard"


def build_ready(request, club, character, membership, now):
    """Build the ready-card context dict.

    Returns a dict with keys ``rows``, ``done_count``, ``total``, ``percent``,
    ``all_done``, ``celebrate``, ``session`` and ``session_title``.

    When there is an upcoming session but no row applies, the card still shows
    with a celebration ("nothing to do is ready"). It is hidden only when
    there is no upcoming session and no row applies.
    """
    if character is None:
        return _empty()

    enabled = set(enabled_features(club))

    session = _next_session(club, now, membership) if "sessions" in enabled else None
    since_date = _since_date(club, now) if "sessions" in enabled else None

    rows = []
    in_setup = bool(
        character.setup_open
        and life.can_act(character)
        and membership is not None
        and character.owner_id == membership.pk
    )

    # --- Downtime points to spend (U924) ---------------------------------
    if "downtime" in enabled and life.can_act(character):
        points = downtime_services.balance(character)
        has_points = points > 0
        downtime_done = (
            since_date is not None
            and not has_points
            and _downtime_done_since(character, since_date)
        )
        if has_points or downtime_done:
            rows.append(
                {
                    "key": "downtime",
                    "label": "Spend your downtime points" if has_points else "Spent points",
                    "detail": (
                        f"You have {points} downtime point{'s' if points != 1 else ''}."
                        if has_points
                        else None
                    ),
                    "url": reverse("downtime:play", args=[club.slug]),
                    "modal_url": None,
                    "done": downtime_done,
                }
            )

    # --- RSVP ------------------------------------------------------------
    if session is not None and session["can_rsvp"]:
        answer = session["my_answer"]
        rows.append(
            {
                "key": "rsvp",
                "label": f"Answer the RSVP for {session['title']}",
                "detail": f"You said {answer.title()}" if answer != "none" else None,
                "url": session["detail_url"],
                "done": answer != "none",
            }
        )

    # --- Session rewards and items from before the app -------------------
    # The full dashboard page leaves these to a fragment, to keep its query budget.
    if not _defers_rewards(request):
        rows.extend(reward_rows(request, club, character, membership))

    # --- Rumour to chase (per member, open rumours only) -----------------
    if "sessions" in enabled and membership is not None:
        rows.extend(_rumour_rows(club, membership))

    # --- Quests to turn in -----------------------------------------------
    if "quests" in enabled:
        pending_quests = ready_quests(club, character)
        has_pending_quests = bool(pending_quests)
        quests_done = (
            since_date is not None
            and not has_pending_quests
            and _quests_done_since(character, since_date)
        )
        if has_pending_quests or quests_done:
            n = len(pending_quests) if has_pending_quests else 0
            quest_url = reverse("quests:index", args=[club.slug])
            quest_modal = None
            quest_detail = None
            if n == 1:
                only = pending_quests[0]
                quest_url = reverse("quests:detail", args=[club.slug, only.pk])
                quest_modal = reverse("accounts:dashboard_quest_turnin", args=[club.slug, only.pk])
                quest_detail = only.name
            rows.append(
                {
                    "key": "quests",
                    "label": f"Turn in {n} quest{'s' if n != 1 else ''}"
                    if has_pending_quests
                    else "Turned in quests",
                    "detail": quest_detail,
                    "url": quest_url,
                    "modal_url": quest_modal,
                    "done": quests_done,
                    "whats_new_badge": _quests_badge(
                        pending_quests,
                        club,
                        since_day(membership, club),
                        local_day(club, now),
                    )
                    if has_pending_quests
                    else None,
                }
            )

    # --- Level up (U135) -------------------------------------------------
    progress = xp_progress(character)
    if progress is not None and progress["level_up_ready"] and life.can_act(character):
        rows.append(
            {
                "key": "level_up",
                "label": "Level up",
                "detail": None,
                "url": reverse("characters:detail", args=[club.slug, character.pk]) + "#level-up",
                "done": False,
            }
        )

    # --- Level choices ---------------------------------------------------
    # The top group: set-up, or the open level-up steps, then unworn armour.
    top_rows = []
    if life.can_act(character):
        build = load_build(character)
        if in_setup:
            top_rows.append(_setup_row(club, character, build))
        else:
            rows.extend(_level_choice_done_rows(club, character, since_date, build))
            top_rows.extend(_levelup_rows(character, build))
            top_rows.extend(_unworn_gear_rows(club, character))
        for row in top_rows:
            row["top"] = True

    # --- Sell junk -------------------------------------------------------
    if "shops" in enabled:
        junk_rows = get_junk_summary(character)["rows"]
        has_junk = bool(junk_rows)

        # What the open stall lists (empty list when stall is closed)
        listed = {r.item.pk: r.quantity for r in listed_rows(character)}

        # Junk item types that are not fully listed in the open stall
        pending = [r for r in junk_rows if listed.get(r.item.pk, 0) < r.quantity]

        # Done via stall: all junk exists and every item type is fully listed
        stall_done = has_junk and not pending

        # Done via sale: no junk left and a sale happened since last session
        sold_done = (
            since_date is not None and not has_junk and _junk_done_since(character, since_date)
        )

        if pending or stall_done or sold_done:
            if pending:
                label = f"Sell {len(pending)} junk item{'s' if len(pending) != 1 else ''}"
                done = False
            elif stall_done:
                listed_total = len(listed)
                label = (
                    f"{listed_total} item{'s' if listed_total != 1 else ''} for sale in your stall"
                )
                done = True
            else:  # sold_done
                label = "Sold junk"
                done = True
            junk_url = reverse("accounts:quick_action_sell_junk", args=[club.slug])
            rows.append(
                {
                    "key": "junk",
                    "label": label,
                    "detail": None,
                    "url": junk_url,
                    "modal_url": junk_url if pending else None,
                    "done": done,
                }
            )

    # --- Character info rows ---------------------------------------------
    optional_info_rows = []
    if not in_setup:
        for row in _character_info_rows(character):
            (optional_info_rows if row.get("optional") else rows).append(row)

    # Skip starting items claim rows when admin marked them done
    starting_items_marked = character.starting_items_marked_done_at is not None or in_setup

    # --- Claim starting equipment ----------------------------------------
    if (
        not starting_items_marked
        and not character.starting_equipment_claimed
        and (character.char_class or character.background)
        and life.can_act(character)
        and StartingEquipmentTemplate.objects.filter(club=club, is_active=True).exists()
    ):
        rows.append(
            {
                "key": "starting_equipment",
                "label": "Claim starting equipment",
                "detail": None,
                "url": reverse("characters:detail", args=[club.slug, character.pk]),
                "done": False,
            }
        )

    # --- Claim magic starting items --------------------------------------
    from starting_equipment.magic import (
        active_template,
        magic_claim_done,
        magic_step_open,
    )

    template = active_template(club)
    if (
        not starting_items_marked
        and template is not None
        and life.can_act(character)
        and magic_step_open(character, template)
        and not magic_claim_done(character)
    ):
        rows.append(
            {
                "key": "magic_starting_items",
                "label": "Claim magic starting items",
                "detail": None,
                "url": reverse(
                    "starting_equipment:magic_step",
                    kwargs={"club_slug": club.slug, "character_pk": character.pk},
                ),
                "done": False,
            }
        )

    # Counted top rows first, then the other rows. An optional top row is never counted.
    rows = [row for row in top_rows if not row.get("optional")] + rows
    for row in rows + top_rows + optional_info_rows:
        row.setdefault("modal_url", None)
        row.setdefault("whats_new_badge", None)

    # The Town row is a pointer, never a to-do: it stays out of the counts (U924).
    pointer_rows = []
    if "shops" in enabled and life.can_act(character):
        pointer_rows.append(
            {
                "key": "town",
                "label": "Visit the Town",
                "detail": format_html("You have {}.", coins(coin_summary(character).available)),
                "url": reverse("shops:index", args=[club.slug]),
                "modal_url": None,
                "done": False,
                "pointer": True,
            }
        )

    display_rows = top_rows + pointer_rows + [row for row in rows if not row.get("top")]

    done_count = sum(1 for row in rows if row["done"])
    total = len(rows)
    percent = int(round(done_count / total * 100)) if total else 0
    all_done = total > 0 and done_count == total
    # Celebrate when all rows are done, or when session exists and no rows apply
    celebrate = all_done or (total == 0 and session is not None)

    return {
        "rows": rows,
        "top_rows": top_rows,
        "display_rows": display_rows,
        "pointer_rows": pointer_rows,
        "optional_info_rows": optional_info_rows,
        "done_count": done_count,
        "total": total,
        "percent": percent,
        "all_done": all_done,
        "celebrate": celebrate,
        "session": session,
        "session_title": session["title"] if session else None,
    }


def _empty():
    return {
        "rows": [],
        "top_rows": [],
        "display_rows": [],
        "pointer_rows": [],
        "optional_info_rows": [],
        "done_count": 0,
        "total": 0,
        "percent": 0,
        "all_done": False,
        "celebrate": False,
        "session": None,
        "session_title": None,
    }


def todo_count(request, club, character, membership, now=None):
    """Return the number of not-done rows on the character's Ready card.

    Returns 0 when ``character`` is None or the character cannot act
    (dead or archived). Otherwise returns the count of rows where
    ``done`` is False from the cached ``build_ready`` result.
    """
    if character is None or not life.can_act(character):
        return 0
    if now is None:
        now = timezone.now()
    ready = _get_cached(request, club, character, membership, now)
    return sum(1 for r in ready["rows"] if not r["done"])


def _get_cached(request, club, character, membership, now):
    cache = getattr(request, _CACHE_ATTR, None)
    if cache is None:
        cache = {}
        setattr(request, _CACHE_ATTR, cache)
    key = getattr(character, "pk", None)
    if key is None:
        return build_ready(request, club, character, membership, now)
    if key in cache:
        return cache[key]
    result = build_ready(request, club, character, membership, now)
    cache[key] = result
    return result


class ReadyDashboardProvider(BaseDashboardProvider):
    """A short to-do list for the next session, with a progress meter."""

    key = "ready"
    order = 0
    template = "accounts/_dashboard_ready.html"

    def get_context(self, request, club, character, membership):
        cached = _get_cached(request, club, character, membership, timezone.now())
        has_potions = (
            "shops" in set(enabled_features(club))
            and life.can_act(character)
            and has_healing_potions(club, timezone.localdate())
        )
        # Optional rows live outside ``rows``, so no count or badge sees them.
        optional_rows = []
        if (
            life.can_act(character)
            and membership is not None
            and character.owner_id == membership.pk
            and not hints.dismissed_at(membership, "todo:describe", character)
        ):
            step = setup.describe_step(character, show_bonus=True)
            if not step.done:
                optional_rows.append(
                    {
                        "key": step.key,
                        "label": "Describe your character",
                        "detail": describe_bonus.left_text(character, True),
                        "url": step.url,
                        "optional": True,
                        "done": False,
                        "dismiss_key": "todo:describe",
                        "character": character,
                    }
                )
        optional_rows.extend(cached["optional_info_rows"])
        if has_potions:
            url = reverse("accounts:quick_action_buy_potions", args=[club.slug])
            optional_rows.append(
                {
                    "key": "buy_potions",
                    "label": "Buy healing potions",
                    "detail": None,
                    "optional": True,
                    "done": False,
                    "url": url,
                    "modal_url": url,
                }
            )
        return {
            **cached,
            "optional_rows": optional_rows,
            "defer_rewards": _defers_rewards(request),
        }

    def should_show(self, request, club, character, membership):
        # Always render so the partial endpoint returns 200 for the refresh.
        # The template sets `hidden` when there is nothing to show.
        return character is not None

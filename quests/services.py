import logging

from django.db import transaction
from django.db.models import Count
from django.utils import timezone

from accounts.features import feature_enabled
from downtime.services import InsufficientPoints
from downtime.services import award as downtime_award
from items.services import StackedPricingService
from items.unit_notes import with_unit_summary
from ledger.services import InsufficientItems, Line, available_items, record_many
from player_characters import life
from player_characters.models import Character

from .models import Quest, QuestCompletion

logger = logging.getLogger(__name__)


class QuestError(Exception):
    pass


class QuestNotLive(QuestError):
    pass


class QuestLimitReached(QuestError):
    pass


class QuestNotAllowed(QuestError):
    pass


class CharacterBlocked(QuestError):
    """A character cannot turn in because their inventory is locked.

    Carries the user-facing lock text and, when the inventory lock is the
    active reason, a URL to the next open starting-items step.
    """

    url = ""


def completions_left(quest):
    if quest.max_completions is None:
        return None
    return max(0, quest.max_completions - quest.completions.count())


def character_completions_left(quest, character):
    if quest.max_per_character is None:
        return None
    used = quest.completions.filter(character=character).count()
    return max(0, quest.max_per_character - used)


def missing_items(quest, character):
    """Return [(item, n_missing)] for requirements the character cannot meet now."""
    have = available_items(character)
    missing = []
    for req in quest.requirements.select_related("item"):
        short = req.quantity - have.get(req.item_id, 0)
        if short > 0:
            missing.append((req.item, short))
    return missing


def turn_in(quest, character, actor, today=None):
    today = today or timezone.localdate()
    with transaction.atomic():
        locked = Character.objects.select_for_update().get(pk=character.pk)
        try:
            life.require_can_buy(locked)
        except life.InventoryLocked as exc:
            blocked = CharacterBlocked(str(exc))
            blocked.url = exc.url
            raise blocked from exc
        except life.LifeError as exc:
            raise CharacterBlocked(str(exc)) from exc
        if quest.club_id != character.club_id:
            raise QuestNotAllowed("This character belongs to a different club.")
        reqs = list(quest.requirements.select_related("item"))
        if not reqs:
            raise QuestNotAllowed("This quest has no requirements.")
        if not quest.is_live_on(today):
            raise QuestNotLive("This quest is not live.")
        if completions_left(quest) == 0:
            raise QuestLimitReached("This quest is full.")
        if character_completions_left(quest, character) == 0:
            raise QuestLimitReached(
                f"{character} has completed this quest the maximum number of times."
            )

        turn_in_lines = [Line(item=r.item, quantity=-r.quantity) for r in reqs]
        turn_in_note = with_unit_summary(f"Turned in for quest {quest.name}", turn_in_lines)
        specs = [
            dict(
                character=character,
                kind="quest_turn_in",
                lines=turn_in_lines,
                note=turn_in_note,
                date=today,
                actor=actor,
            )
        ]
        reward_lines = []
        coins = 0
        downtime_points = 0
        for rw in quest.rewards.select_related("item"):
            if rw.item_id and rw.quantity > 0:
                reward_lines.append(Line(item=rw.item, quantity=rw.quantity))
            coins += rw.coins
            downtime_points += rw.downtime_points
        if coins > 0:
            reward_lines.append(Line(coins=coins))
        if reward_lines:
            reward_note = with_unit_summary(f"Reward for quest {quest.name}", reward_lines)
            specs.append(
                dict(
                    character=character,
                    kind="quest_reward",
                    lines=reward_lines,
                    note=reward_note,
                    date=today,
                    actor=actor,
                )
            )
        record_many(specs)
        completion = QuestCompletion.objects.create(quest=quest, character=character, date=today)
        if downtime_points:
            if feature_enabled(character.club, "downtime"):
                downtime_award(
                    character,
                    downtime_points,
                    note=f"Reward for quest {quest.name}",
                    by=actor,
                    kind="award",
                    source=f"quest:{completion.pk}",
                    club=quest.club,
                )
            else:
                # Downtime off: record the reward, pay it on switch-on.
                completion.held_downtime_points = downtime_points
                completion.save(update_fields=["held_downtime_points"])
        return completion


def _missing_text(missing):
    return (
        "Missing "
        + ", ".join(StackedPricingService.unit_label(item, n) for item, n in missing)
        + "."
    )


def ready_quests(character, today=None):
    """List of quests the character can finish now, ordered by name, pk."""
    today = today or timezone.localdate()
    have = available_items(character)
    quests = (
        Quest.objects.for_club(character.club)
        .live_on(today)
        .annotate(done=Count("completions"))
        .prefetch_related("requirements__item", "rewards__item")
        .order_by("name", "pk")
    )
    ready = []
    for quest in quests:
        if completions_left(quest) == 0:
            continue
        if character_completions_left(quest, character) == 0:
            continue
        reqs = list(quest.requirements.all())
        if not reqs:
            continue
        if any(have.get(r.item_id, 0) < r.quantity for r in reqs):
            continue
        ready.append(quest)
    return ready


def turn_in_all(character, actor, today=None):
    """Turn in every ready quest for the character, one by one.

    Returns (completed, failed): completed is a list of Quest objects,
    failed is a list of (quest, reason) tuples.
    """
    today = today or timezone.localdate()
    completed = []
    failed = []
    for quest in ready_quests(character, today=today):
        try:
            turn_in(quest, character, actor, today=today)
            completed.append(quest)
        except CharacterBlocked:
            # Every later call would fail the same way; stop.
            break
        except QuestError as exc:
            failed.append((quest, str(exc)))
        except InsufficientItems:
            missing = missing_items(quest, character)
            failed.append((quest, _missing_text(missing)))
    return completed, failed


def needed_by_open_quests(character, today=None):
    """Map item id to the open quests asking for it that this character can still complete.

    Open means live today, under the club limit and under this character's limit.
    Returns {} when quests are off for the character's club.
    """
    if not feature_enabled(character.club, "quests"):
        return {}
    from django.db.models import Count

    from .models import Quest

    today = today or timezone.localdate()
    counts = {
        row["quest"]: row["n"]
        for row in QuestCompletion.objects.filter(character=character)
        .values("quest")
        .annotate(n=Count("id"))
    }
    quests = (
        Quest.objects.for_club(character.club)
        .live_on(today)
        .annotate(done=Count("completions"))
        .prefetch_related("requirements")
        .order_by("name", "pk")
    )
    needed = {}
    for quest in quests:
        if quest.max_completions is not None and quest.done >= quest.max_completions:
            continue
        if (
            quest.max_per_character is not None
            and counts.get(quest.pk, 0) >= quest.max_per_character
        ):
            continue
        for req in quest.requirements.all():
            needed.setdefault(req.item_id, []).append(quest)
    return needed


def pay_held_quest_points(club, by=None):
    """Pay held quest downtime points for a club when downtime comes back on.

    For each QuestCompletion with a hold, pay the held points and clear it.
    Idempotent: a second run finds nothing held. On InsufficientPoints the hold
    is left in place and the failure is logged.
    """
    with transaction.atomic():
        completions = (
            QuestCompletion.objects.for_club(club)
            .filter(held_downtime_points__gt=0)
            .select_for_update()
            .order_by("pk")
        )
        for completion in completions:
            pts = completion.held_downtime_points
            try:
                downtime_award(
                    completion.character,
                    pts,
                    note=f"Reward for quest {completion.quest.name}",
                    by=by,
                    kind="award",
                    source=f"quest:{completion.pk}",
                    club=completion.quest.club,
                )
            except InsufficientPoints as e:
                # Leave the hold in place; try again next time.
                logger.warning("Held quest payout failed for %s: %s", completion, e)
                continue
            completion.held_downtime_points = 0
            completion.save(update_fields=["held_downtime_points"])

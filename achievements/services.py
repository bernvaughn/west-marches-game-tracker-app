from django.db import transaction

from player_items.notices import join_names, notify_decision

from .models import AchievementState, CharacterAchievement
from .rules import all_rules, club_today, get_rule

TITLE_MAX = 60
NOTE_MAX = 200


def _notice_text(character, titles):
    if len(titles) == 1:
        return f"{character.name} earned an achievement: {titles[0]}."
    return f"{character.name} earned {len(titles)} achievements: {join_names(titles)}."


def sync(character, *, notify=True):
    """Store new rule achievements. Unchecked rules and new states fill in silently."""
    rules = all_rules()
    with transaction.atomic():
        state, fresh = AchievementState.objects.select_for_update().get_or_create(
            character=character
        )
        known = set(state.known_rules)
        earned = set(character.achievements.exclude(key="").values_list("key", flat=True))
        new_rows = []
        for rule in rules:
            if rule.key in earned:
                continue
            day = rule.earned_on(character)
            if not day:
                continue
            new_rows.append(
                CharacterAchievement.objects.create(
                    club=character.club,
                    character=character,
                    key=rule.key,
                    earned_on=day,
                    backfilled=fresh or rule.key not in known,
                )
            )
        state.known_rules = sorted(known | {r.key for r in rules})
        state.save(update_fields=["known_rules"])
    loud = [row for row in new_rows if not row.backfilled]
    if loud and notify and not character.is_archived:
        notify_decision(
            character.owner, character, _notice_text(character, [r.display_title for r in loud])
        )
    return new_rows


def give(character, title, note, by, earned_on=None):
    """A GM gives a free-text achievement. Always tells the owner."""
    title = (title or "").strip()
    note = (note or "").strip()
    if not title or not note:
        raise ValueError("An achievement needs a title and a note.")
    if len(title) > TITLE_MAX or len(note) > NOTE_MAX:
        raise ValueError("The title or the note is too long.")
    if by.club_id != character.club_id:
        raise ValueError("The giver is not in the character's club.")
    row = CharacterAchievement.objects.create(
        club=character.club,
        character=character,
        title=title,
        note=note,
        given_by=by,
        earned_on=earned_on or club_today(character.club),
    )
    notify_decision(
        character.owner, character, f"A game master gave {character.name} an achievement: {title}."
    )
    return row


def remove(achievement):
    """Remove a GM-given achievement. A rule row is never taken away."""
    if achievement.key:
        raise ValueError("A rule achievement cannot be removed.")
    achievement.delete()


def achievements_for(character):
    """Rule rows in registry order, then GM rows by date."""
    if not AchievementState.objects.filter(character=character).exists():
        sync(character, notify=False)
    rows = list(character.achievements.all())
    order = {r.key: i for i, r in enumerate(all_rules())}
    rule_rows = sorted((r for r in rows if r.key in order), key=lambda r: order[r.key])
    gm_rows = [r for r in rows if not r.key]
    gm_rows.sort(key=lambda r: (r.earned_on, r.id))
    return rule_rows + gm_rows


__all__ = ["sync", "give", "remove", "achievements_for", "get_rule"]

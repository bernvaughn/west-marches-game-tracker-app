"""The steps a level-up leaves open, and the run that walks through them.

``steps()`` lists a step while the character has that kind of thing, done or not, so the
count "Step N of M" holds still during a run. A session marker says a run is underway, so
only a run ends on the sheet with the fanfare.
"""

from dataclasses import dataclass

from django.http import HttpRequest, HttpResponseRedirect
from django.urls import reverse

from character_build import hit_points
from character_build.build import BuildState, choice_slots, load_build
from character_build.choices import split_pending
from spells import casting, pick_service, swaps
from spells import picks as spell_picks

from .models import Character

SESSION_KEY = "levelup_run"

# Set-up step keys that have a different key here.
LEVELUP_KEYS = {"choices": "level_choices"}


@dataclass(frozen=True)
class Step:
    key: str
    label: str
    url: str
    done: bool
    optional: bool = False
    detail: str = ""


@dataclass(frozen=True)
class Progress:
    position: int
    total: int
    label: str


def _url(name: str, character: Character, *extra) -> str:
    return reverse(name, args=[character.club.slug, character.pk, *extra])


def steps(character: Character, build: BuildState | None = None) -> list[Step]:
    """Return the level-up steps that apply now, in order. The swap is optional and last."""
    if build is None:
        build = load_build(character)
    rows = []
    open_choices, waiting_choices = split_pending(character, build=build)
    if open_choices or waiting_choices or build.parts_slots or choice_slots(character, build=build):
        rows.append(
            Step(
                "level_choices",
                "Level choices",
                _url("character_build:choices_deck", character),
                not open_choices,
                detail=f"{len(open_choices)} choice{'s' if len(open_choices) != 1 else ''} open"
                if open_choices
                else "",
            )
        )
    if any(
        not row.first_level and row.die is not None
        for row in hit_points.levels(character, build=build)
    ):
        pending = hit_points.pending_levels(character, build=build)
        rows.append(
            Step(
                "hit_points",
                "Hit points",
                _url("character_build:hit_points", character),
                not pending,
                detail=", ".join(f"{lv.class_name} {lv.class_level}" for lv in pending),
            )
        )
    if casting.sources(character, build=build):
        counts = spell_picks.counts_for([character])
        missing = pick_service.missing(character, counts, build=build)
        rows.append(
            Step(
                "spells",
                "Spells",
                _url("spells:choose", character),
                not missing,
                detail=", ".join(missing),
            )
        )
        offer = swaps.open_offers(character).first()
        if offer is not None:
            rows.append(
                Step(
                    "spell_swap",
                    "Swap a spell",
                    _url("spells:swap", character, offer.pk),
                    False,
                    optional=True,
                    detail=f"{offer.source_label} level {offer.class_level}",
                )
            )
    return rows


def next_step(rows: list[Step], key: str | None = None) -> Step | None:
    """Return the first open required step after ``key``, then any open required step.

    The open optional step comes last. Never return the step ``key`` itself.
    """
    keys = [row.key for row in rows]
    start = keys.index(key) + 1 if key in keys else 0
    candidates = rows[start:] + rows[:start]
    open_rows = [row for row in candidates if not row.done and row.key != key]
    return next((row for row in open_rows if not row.optional), None) or next(iter(open_rows), None)


def progress(character: Character, key: str, build: BuildState | None = None) -> Progress | None:
    """Return the position of step ``key``, or None when it is not listed or all are done."""
    rows = steps(character, build)
    if all(row.done for row in rows):
        return None
    for position, row in enumerate(rows, 1):
        if row.key == key:
            return Progress(position, len(rows), row.label)
    return None


def start_run(request: HttpRequest, character: Character) -> None:
    run = dict(request.session.get(SESSION_KEY, {}))
    run[str(character.pk)] = character.level
    request.session[SESSION_KEY] = run


def _running(request: HttpRequest, character: Character) -> bool:
    run = request.session.get(SESSION_KEY) or {}
    return character.level is not None and run.get(str(character.pk)) == character.level


def _clear_run(request: HttpRequest, character: Character) -> None:
    run = dict(request.session.get(SESSION_KEY, {}))
    run.pop(str(character.pk), None)
    request.session[SESSION_KEY] = run


def next_url(
    request: HttpRequest,
    character: Character,
    key: str | None,
    *,
    consume: bool = False,
    rows: list[Step] | None = None,
) -> str | None:
    """Return the URL of the next open step, or the sheet with the fanfare at the end of a run."""
    step = next_step(steps(character) if rows is None else rows, key)
    if step is not None:
        return step.url
    if not _running(request, character):
        return None
    if consume:
        _clear_run(request, character)
    sheet = _url("characters:detail", character)
    return f"{sheet}?leveled={character.level}"


def redirect_after_save(
    request: HttpRequest, character: Character, key: str, fallback_url: str
) -> HttpResponseRedirect:
    """Continue the level-up run after a save that completed the current step."""
    rows = steps(character)
    # The swap step leaves the list when its last offer closes, so it needs no done flag.
    # The swap is last: outside a run there is nothing to go back to.
    if key == "spell_swap":
        listed = _running(request, character)
    else:
        listed = any(row.key == key and row.done for row in rows)
    if listed:
        url = next_url(request, character, key, consume=True, rows=rows)
        if url is not None:
            if "?leveled=" not in url:
                start_run(request, character)
            return HttpResponseRedirect(url)
    return HttpResponseRedirect(fallback_url)

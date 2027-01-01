"""Read character setup progress from the same saved state as the step pages."""

from dataclasses import dataclass

from django.contrib.humanize.templatetags.humanize import apnumber
from django.http import HttpRequest, HttpResponseRedirect
from django.urls import reverse

from character_build import hit_points
from character_build.build import BuildState, choice_slots, load_build
from character_build.choices import split_pending
from spells import casting, pick_service
from spells import picks as spell_picks
from starting_equipment.magic import (
    active_template,
    entitlement_for_level,
    magic_claim_done,
    magic_step_open,
    starting_level_of,
)
from starting_equipment.services import would_grant

from . import describe_bonus, levelup
from .models import ABILITIES, Character


@dataclass(frozen=True)
class SetupStep:
    key: str
    label: str
    url: str
    applies: bool
    done: bool
    optional: bool = False
    locked_reason: str = ""
    skippable: bool = True
    cost: str = ""
    detail: str = ""

    @property
    def locked(self):
        return bool(self.locked_reason)


@dataclass(frozen=True)
class Progress:
    position: int | None
    total: int
    done: int
    left: int
    step: SetupStep | None
    open: int = 0
    optional_open: int = 0

    @property
    def left_text(self) -> str:
        """Say how many steps are open, and how many of them are optional."""
        if not self.open:
            return ""
        if not self.left:
            return f"{_count(self.optional_open)} optional step{_s(self.optional_open)} left."
        text = f"{_count(self.open)} step{_s(self.open)} left."
        if self.optional_open:
            verb = "is" if self.optional_open == 1 else "are"
            text += f" {_count(self.optional_open)} of them {verb} optional."
        return text


def _count(n: int) -> str:
    """Write a number below ten as a word, capitalized."""
    return str(apnumber(n)).capitalize()


def _s(n: int) -> str:
    return "" if n == 1 else "s"


def needs_class_for_gear(character: Character) -> bool:
    """True while a class pick would still grant starting gear."""
    if character.char_class.strip() or character.class_option_id is not None:
        return False
    if character.starting_equipment_claimed or character.starting_items_marked_done_at:
        return False
    return active_template(character.club_id) is not None


def hub_url(character: Character) -> str:
    return _character_url("characters:setup", character)


def sheet_url(character: Character) -> str:
    return _character_url("characters:detail", character)


def _character_url(name: str, character: Character) -> str:
    return reverse(name, kwargs={"club_slug": character.club.slug, "pk": character.pk})


def _starting_steps(character: Character) -> list[SetupStep]:
    template = active_template(character.club_id)
    if template is None:
        return []

    def equipment_url(name):
        return reverse(
            name, kwargs={"club_slug": character.club.slug, "character_pk": character.pk}
        )

    marked_done = bool(character.starting_items_marked_done_at)
    gear_done = (
        marked_done or character.starting_equipment_claimed or not would_grant(character, template)
    )
    rows = [
        SetupStep(
            "gear",
            "Starting gear",
            equipment_url("starting_equipment:choices"),
            True,
            gear_done,
            cost="You start without the gear your class gives.",
        )
    ]
    if entitlement_for_level(template, starting_level_of(character)):
        magic_done = marked_done or magic_claim_done(character)
        rows.append(
            SetupStep(
                "magic",
                "Magic items",
                equipment_url("starting_equipment:magic_step"),
                True,
                magic_done,
                cost="You start without your starting magic items.",
                locked_reason=(
                    "Claim your starting gear first."
                    if not magic_done and not magic_step_open(character, template)
                    else ""
                ),
            )
        )
    return rows


def describe_step(character, *, show_bonus):
    left = describe_bonus.left_text(character, show_bonus)
    label = "Describe your character"
    anchor = describe_bonus.first_anchor(character) or "form-appearance"
    return SetupStep(
        "describe",
        f"{label}. {left}" if left else label,
        _character_url("characters:setup_about", character) + f"#{anchor}",
        True,
        not describe_bonus.parts_left(character),
        optional=True,
    )


def steps(
    character: Character, build: BuildState | None = None, *, show_bonus=False
) -> list[SetupStep]:
    """Return the applicable steps in order."""
    if build is None:
        build = load_build(character)

    edit = _character_url("characters:edit", character)
    details = edit + "#form-details"
    open_choices, waiting_choices = split_pending(character, build=build)
    hp_levels = hit_points.levels(character, build=build)
    spell_sources = casting.sources(character, build=build)
    rows = [
        SetupStep("name", "Name", details, True, True, skippable=False),
        SetupStep(
            "origin",
            "Class and origin",
            details,
            True,
            all(
                value.strip()
                for value in (character.char_class, character.species, character.background)
            ),
            skippable=False,
        ),
        *_starting_steps(character),
        SetupStep(
            "abilities",
            "Ability scores",
            _character_url("character_build:abilities", character),
            True,
            all(getattr(character, ability) is not None for ability, _, _ in ABILITIES),
            cost="Your sheet shows no ability scores, so its numbers are wrong.",
        ),
    ]
    # A saved parts-only pick keeps its step visible after the last pending choice is done.
    if open_choices or waiting_choices or build.parts_slots or choice_slots(character, build=build):
        rows.append(
            SetupStep(
                "choices",
                "Features and feats",
                _character_url("character_build:choices_deck", character),
                True,
                not open_choices,
                cost="Features and feats you did not pick do not apply.",
            )
        )
    if any(not row.first_level and row.die is not None for row in hp_levels):
        rows.append(
            SetupStep(
                "hit_points",
                "Hit points",
                _character_url("character_build:hit_points", character),
                True,
                not any(row.pending for row in hp_levels),
                cost="Your hit point total is not final.",
            )
        )
    if spell_sources:
        counts = spell_picks.counts_for([character])
        rows.append(
            SetupStep(
                "spells",
                "Spells",
                _character_url("spells:choose", character),
                True,
                not pick_service.missing(character, counts, build=build),
                cost="You have not chosen all your spells.",
            )
        )
    anchor = describe_bonus.first_anchor(character) or "form-appearance"
    rows.append(
        SetupStep(
            "about",
            "About your character",
            _character_url("characters:setup_about", character) + f"#{anchor}",
            True,
            not describe_bonus.parts_left(character),
            optional=True,
            detail=describe_bonus.left_text(character, show_bonus),
        )
    )
    return rows


def _next(rows: list[SetupStep]) -> SetupStep | None:
    return next((row for row in rows if not row.done and not row.locked), None)


def _after(rows: list[SetupStep], key: str) -> SetupStep | None:
    for index, row in enumerate(rows):
        if row.key == key:
            return _next(rows[index + 1 :])
    return _next(rows)


def progress(
    character: Character, key: str | None = None, build: BuildState | None = None
) -> Progress:
    """Count progress and report the position of the requested or next step."""
    return progress_from_steps(steps(character, build), key)


def progress_from_steps(rows: list[SetupStep], key: str | None = None) -> Progress:
    """Summarize an already loaded checklist."""
    step = _next(rows) if key is None else next((row for row in rows if row.key == key), None)
    position = next((i for i, row in enumerate(rows, 1) if row == step), None)
    return Progress(
        position=position,
        total=len(rows),
        done=sum(row.done for row in rows),
        left=sum(not row.optional and not row.done for row in rows),
        step=step,
        open=sum(not row.done for row in rows),
        optional_open=sum(row.optional and not row.done for row in rows),
    )


def blockers(rows: list[SetupStep]) -> list[SetupStep]:
    """Return the open steps that stop "Ready to play"."""
    return [row for row in rows if not row.done and not row.skippable]


def still_open(rows: list[SetupStep]) -> list[SetupStep]:
    """Return the open steps a player can leave for later, optional ones included."""
    return [row for row in rows if not row.done and row.skippable]


def next_step(character: Character, build: BuildState | None = None) -> SetupStep | None:
    return _next(steps(character, build))


def step_after(character: Character, key: str, build: BuildState | None = None) -> SetupStep | None:
    return _after(steps(character, build), key)


def redirect_after_save(
    request: HttpRequest, character: Character, key: str, fallback_url: str
) -> HttpResponseRedirect:
    """Continue setup after a save that completed the current step."""
    if character.setup_open:
        rows = steps(character)
        if any(row.key == key and row.done for row in rows):
            step = _after(rows, key)
            return HttpResponseRedirect(step.url if step else hub_url(character))
        return HttpResponseRedirect(fallback_url)
    return levelup.redirect_after_save(
        request, character, levelup.LEVELUP_KEYS.get(key, key), fallback_url
    )

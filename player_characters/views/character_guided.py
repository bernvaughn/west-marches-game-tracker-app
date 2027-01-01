"""Guided first character: two short steps that open character setup."""

from django.contrib import messages
from django.shortcuts import redirect, render
from django.utils.decorators import method_decorator
from django.views import View

from accounts.mixins import ClubContextMixin, ClubScopedMixin, PermissionMixin
from accounts.permissions import club_member_required
from accounts.plan_limits import LimitReached, require_room
from character_options.background_notes import no_rules_notes
from character_options.defaults import EASY_FIRST_CLASSES
from character_options.editions import club_edition, edition_q
from character_options.models import Background, CharacterClass, Species
from sandbox.conf import demo_mode
from sandbox.player_rules import existing_character
from starting_equipment.models import StartingEquipmentTemplate

from ..character_forms import CharacterForm
from ..models import OTHER
from ..xp_levels import base_xp
from .characters import finish_new_character

GUIDED_PLACEHOLDERS = {
    "char_class": "Choose a class",
    "species": "Choose a species",
    "background": "Choose a background",
}

SUMMARY_FIELDS = (
    ("char_class", CharacterClass),
    ("species", Species),
    ("background", Background),
)


def _with_no_rules_lines(club, edition, summaries, club_admin=False):
    """Add the no-rules-data line to each background that has none, with or without a summary."""
    merged = dict(summaries)
    for name, line in no_rules_notes(club, edition, club_admin).items():
        merged[name] = f"{merged[name]} {line}" if name in merged else f"{name}: {line}"
    return merged


def _option_rows(club):
    """Lines and SRD flags per select id and option name: three queries, whatever the count."""
    edition = club_edition(club)
    rows_by_field = {}
    for field_name, model in SUMMARY_FIELDS:
        rows = (
            model.objects.for_club(club)
            .filter(is_active=True)
            .filter(edition_q(edition))
            .exclude(summary="")
            .values_list("name", "summary", "is_srd")
        )
        rows_by_field[f"id_{field_name}"] = {
            name: (summary, is_srd) for name, summary, is_srd in rows if name != OTHER
        }
    return edition, rows_by_field


def _option_summaries(club, club_admin=False, rows=None):
    """Plain lines per select id and option name."""
    edition, rows_by_field = rows or _option_rows(club)
    summaries = {
        field_id: {name: f"{name}: {summary}" for name, (summary, _srd) in rows_.items()}
        for field_id, rows_ in rows_by_field.items()
    }
    summaries["id_background"] = _with_no_rules_lines(
        club, edition, summaries["id_background"], club_admin
    )
    return summaries


COMPARE_FIELDS = (
    ("char_class", "Compare the classes", True),
    ("species", "Compare the species", False),
)


def _compare_lists(form, rows):
    """One list per class and species select: a row for each option, in select order."""
    _edition, rows_by_field = rows
    lists = []
    for field_name, title, badges in COMPARE_FIELDS:
        known = rows_by_field[f"id_{field_name}"]
        items = []
        for value, label in form.fields[field_name].widget.choices:
            if value in ("", OTHER):
                continue
            summary, is_srd = known.get(value, ("", False))
            items.append(
                {
                    "value": value,
                    "name": label,
                    "summary": summary,
                    "easy": badges and is_srd and value in EASY_FIRST_CLASSES,
                }
            )
        lists.append({"select_id": f"id_{field_name}", "title": title, "items": items})
    return lists


class GuidedCharacterForm(CharacterForm):
    """Name, pronouns, class, species and background for the guided steps.

    Class, species and background are optional, so the same form validates
    step 1 data alone. The declared ``alignment`` field stays (nothing renders
    it and nothing saves it), because ``_match_saved_dropdowns`` loops over
    it.
    """

    class Meta(CharacterForm.Meta):
        fields = ["name", "char_class", "species", "background", "pronouns"]

    def __init__(self, *args, club, **kwargs):
        kwargs["choose_owner"] = False
        super().__init__(*args, club=club, **kwargs)
        del self.fields["height_feet"], self.fields["height_inches"]
        for name, label in GUIDED_PLACEHOLDERS.items():
            field = self.fields[name]
            field.widget.choices = [
                (value, label if value == "" else text) for value, text in field.widget.choices
            ]
            field.help_text = "You can pick this later."
            field.widget.attrs["aria-describedby"] = f"id_{name}_helptext id_{name}_summary"


def _demo_repeat(club, membership):
    """In demo mode a visitor keeps one character: the existing one, or None."""
    if not demo_mode():
        return None
    if membership is None:
        return None
    return existing_character(club, membership)


def _step1_context(form):
    return {"form": form}


def _step2_context(club, form, name, pronouns, plan_notice=None, club_admin=False):
    rows = _option_rows(club)
    return {
        "has_starting_gear": StartingEquipmentTemplate.objects.filter(
            club=club, is_active=True
        ).exists(),
        "form": form,
        "name": name,
        "pronouns": pronouns,
        "plan_notice": plan_notice,
        "option_summaries": _option_summaries(club, club_admin, rows),
        "compare_lists": _compare_lists(form, rows),
    }


@method_decorator(club_member_required, name="dispatch")
class GuidedStep1View(ClubScopedMixin, PermissionMixin, ClubContextMixin, View):
    """Step 1: name and pronouns."""

    def get(self, request, club_slug):
        if self.membership is None:
            return redirect("characters:create", club_slug=self.club.slug)
        if (repeat := _demo_repeat(self.club, self.membership)) is not None:
            messages.info(request, "The demo allows one character. Here is yours.")
            return redirect("characters:detail", club_slug=self.club.slug, pk=repeat.pk)
        form = GuidedCharacterForm(
            club=self.club,
            initial={
                "name": request.GET.get("name", ""),
                "pronouns": request.GET.get("pronouns", ""),
            },
            club_admin=self.is_club_admin(request.user, self.club),
        )
        return render(
            request,
            "player_characters/characters/guided_step1.html",
            _step1_context(form),
        )


@method_decorator(club_member_required, name="dispatch")
class GuidedStep2View(ClubScopedMixin, PermissionMixin, ClubContextMixin, View):
    """Step 2: class, species and background, then create the character."""

    def get(self, request, club_slug):
        if self.membership is None:
            return redirect("characters:create", club_slug=self.club.slug)
        if (repeat := _demo_repeat(self.club, self.membership)) is not None:
            messages.info(request, "The demo allows one character. Here is yours.")
            return redirect("characters:detail", club_slug=self.club.slug, pk=repeat.pk)
        form = GuidedCharacterForm(
            request.GET, club=self.club, club_admin=self.is_club_admin(request.user, self.club)
        )
        if form.errors.get("name"):
            # The name came back blank or too long: show step 1 with the error.
            return render(
                request,
                "player_characters/characters/guided_step1.html",
                _step1_context(form),
            )
        name = form.cleaned_data.get("name", "")
        pronouns = form.cleaned_data.get("pronouns", "")
        return render(
            request,
            "player_characters/characters/guided_step2.html",
            _step2_context(
                self.club,
                form,
                name,
                pronouns,
                club_admin=self.is_club_admin(request.user, self.club),
            ),
        )

    def post(self, request, club_slug):
        if self.membership is None:
            return redirect("characters:create", club_slug=self.club.slug)
        if (repeat := _demo_repeat(self.club, self.membership)) is not None:
            messages.info(request, "The demo allows one character. Here is yours.")
            return redirect("characters:detail", club_slug=self.club.slug, pk=repeat.pk)
        form = GuidedCharacterForm(
            request.POST, club=self.club, club_admin=self.is_club_admin(request.user, self.club)
        )
        if form.is_valid():
            try:
                require_room(self.club, "characters")
            except LimitReached as exc:
                return render(
                    request,
                    "player_characters/characters/guided_step2.html",
                    _step2_context(
                        self.club,
                        form,
                        form.data.get("name", ""),
                        form.data.get("pronouns", ""),
                        plan_notice=exc.message,
                        club_admin=self.is_club_admin(request.user, self.club),
                    ),
                )
            character = form.save(commit=False)
            character.owner = self.membership
            character.level = self.club.starting_level
            character.xp = base_xp(character.level)
            character.setup_open = True
            character.save()
            return finish_new_character(request, self.club, character)
        if form.errors.get("name"):
            # A bad name belongs on step 1.
            return render(
                request,
                "player_characters/characters/guided_step1.html",
                _step1_context(form),
            )
        return render(
            request,
            "player_characters/characters/guided_step2.html",
            _step2_context(
                self.club,
                form,
                form.data.get("name", ""),
                form.data.get("pronouns", ""),
                club_admin=self.is_club_admin(request.user, self.club),
            ),
        )

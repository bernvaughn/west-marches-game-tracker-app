"""The optional About page: pronouns, alignment and descriptions."""

from django import forms
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import render
from django.views.decorators.http import require_http_methods

from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404
from player_characters import describe_bonus, setup
from player_characters.access import can_edit_character
from player_characters.character_forms import (
    WEIGHT_WIDGET,
    AboutTextWidget,
    AppearanceFields,
    _dropdown,
    _dropdown_with_other,
    other_text,
)
from player_characters.models import (
    ALIGNMENT_CHOICES,
    OTHER,
    PERSONALITY_FIELDS,
    PRONOUNS_CHOICES,
    Character,
)

FIELDS = [
    "pronouns",
    "alignment",
    "weight_lb",
    "physical_description",
    *PERSONALITY_FIELDS,
    "description",
]


class AboutForm(AppearanceFields, forms.ModelForm):
    pronouns = forms.CharField(
        label="Pronouns",
        required=False,
        widget=forms.Select(choices=_dropdown_with_other(PRONOUNS_CHOICES)),
    )
    pronouns_freetext = forms.CharField(label="Pronouns (other)", required=False, max_length=60)
    alignment = forms.CharField(
        label="Alignment",
        required=False,
        widget=forms.Select(choices=_dropdown(ALIGNMENT_CHOICES)),
    )
    description = forms.CharField(
        label="Additional details",
        required=False,
        widget=forms.Textarea(attrs={"rows": 6}),
        help_text=(
            "History, goals or other notes about your character. "
            "Put looks in Physical description. You can change it later."
        ),
    )

    class Meta:
        model = Character
        fields = FIELDS
        widgets = {
            "weight_lb": WEIGHT_WIDGET,
            "physical_description": AboutTextWidget,
            **{name: AboutTextWidget(count_from=1800, rows=3) for name in PERSONALITY_FIELDS},
        }

    field_order = ["pronouns", "pronouns_freetext", *FIELDS[1:]]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._match_saved_dropdowns()

    def _match_saved_dropdowns(self):
        for field in ("pronouns", "alignment"):
            saved = (self.initial.get(field) or "").strip()
            if not saved:
                continue
            choices = self.fields[field].widget.choices
            match = next(
                (v for v, _label in choices if v and v.casefold() == saved.casefold()), None
            )
            if match is not None:
                self.initial[field] = match
            elif field == "alignment":
                self.fields[field].widget.choices = [*choices, (saved, saved)]
            else:
                self.initial[field] = OTHER
                self.initial["pronouns_freetext"] = saved

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("pronouns") == OTHER:
            cleaned["pronouns"] = other_text(self, cleaned, "pronouns", "pronouns")
        return cleaned


@club_member_required
@require_http_methods(["GET", "POST"])
def about(request, club_slug, pk):
    character = club_get_object_or_404(request, Character, pk=pk)
    if not can_edit_character(request.user, character):
        raise PermissionDenied
    sheet_url = setup.sheet_url(character)
    form = AboutForm(request.POST or None, instance=character)
    if request.method == "POST" and form.is_valid():
        character = form.save(commit=False)
        with transaction.atomic():
            character.save(update_fields=[*FIELDS, "height_in"])
            extra = describe_bonus.reward_owner(request.user, character)
        messages.success(request, f"Saved {character.name}.{extra}")
        fallback = setup.hub_url(character) if character.setup_open else sheet_url
        return setup.redirect_after_save(request, character, "about", fallback)
    return render(
        request,
        "player_characters/characters/setup_about.html",
        {
            "character": character,
            "form": form,
            "sheet_url": sheet_url,
            "title": "About your character",
            "describe_bonus": describe_bonus.owner_points(character, request.user),
        },
    )

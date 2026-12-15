"""Forms for enchantment management (club admin only)."""

from django import forms
from django.db.models.functions import Lower

from ledger.coins import CoinsField

from .models import Enchantment, ItemTag
from .traits import normalize_traits


class EnchantmentForm(forms.ModelForm):
    """Form for creating or editing an enchantment (club scoped)."""

    flat = CoinsField(
        required=False,
        label="Flat price (cp)",
        help_text="Flat price added per unit of the base item.",
    )
    choices = forms.CharField(
        required=False,
        label="Choices (one per line)",
        help_text="List of choice strings, e.g. Fire, Cold. Empty means no choice.",
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 3}),
    )

    def __init__(self, club, *args, **kwargs):
        self.club = club
        super().__init__(*args, **kwargs)
        # Limit all tag fields to this club's tags.
        # Include retired tags only when already chosen on the instance (like ItemForm does).
        for field_name in [
            "tags_added",
            "tags_removed",
            "require_all",
            "require_any",
            "require_none",
        ]:
            qs = ItemTag.objects.filter(club=club, retired=False)
            if self.instance.pk:
                chosen = getattr(self.instance, field_name).all()
                if chosen.exists():
                    chosen_pks = chosen.values_list("pk", flat=True)
                    qs = qs | ItemTag.objects.filter(club=club, pk__in=chosen_pks)
            self.fields[field_name].queryset = qs.order_by(Lower("name"))
        # Set initial flat from flat_cp
        if self.instance.pk and self.instance.flat_cp:
            self.initial["flat"] = self.instance.flat_cp
        # Set initial choices from JSON list
        if self.instance.pk and self.instance.choices:
            self.initial["choices"] = "\n".join(self.instance.choices)

    def clean_traits(self):
        return normalize_traits(self.cleaned_data.get("traits"))

    def clean_name_pattern(self):
        pattern = self.cleaned_data["name_pattern"].strip()
        if pattern.count("{base}") != 1:
            raise forms.ValidationError("The pattern must contain {base} exactly once.")
        return pattern

    def clean_choices(self):
        raw = self.cleaned_data["choices"]
        if not raw:
            return []
        # Split by lines, strip whitespace, filter empty
        choices = [c.strip() for c in raw.splitlines() if c.strip()]
        # Check for duplicates ignoring case
        lowered = [c.lower() for c in choices]
        if len(lowered) != len(set(lowered)):
            raise forms.ValidationError("Choices must be unique, ignoring case.")
        return choices

    def clean(self):
        cleaned = super().clean()
        choices = cleaned.get("choices") or []
        choice_label = cleaned.get("choice_label", "").strip()
        # Assign cleaned choices to the instance so model validation sees them.
        # This lets an admin clear both choices and choice_label together.
        self.instance.choices = choices
        if choices and not choice_label:
            self.add_error(
                "choice_label",
                "A choice label is required when choices are set.",
            )
        return cleaned

    def save(self, commit=True):
        self.instance.club = self.club
        # Save flat to flat_cp
        self.instance.flat_cp = self.cleaned_data.get("flat") or 0
        # Save choices as list (already assigned in clean, but ensure it's set)
        self.instance.choices = self.cleaned_data.get("choices") or []
        return super().save(commit=commit)

    class Meta:
        model = Enchantment
        fields = [
            "name_pattern",
            "rarity",
            "description",
            "traits",
            "gm_details",
            "no_starting_equipment",
            "cannot_be_removed",
            "choice_label",
            "tags_added",
            "tags_removed",
            "require_all",
            "require_any",
            "require_none",
        ]
        widgets = {
            "name_pattern": forms.TextInput(attrs={"class": "form-control"}),
            "rarity": forms.Select(attrs={"class": "form-control"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "traits": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "gm_details": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "choice_label": forms.TextInput(attrs={"class": "form-control"}),
            "tags_added": forms.CheckboxSelectMultiple(attrs={"class": "form-control"}),
            "tags_removed": forms.CheckboxSelectMultiple(attrs={"class": "form-control"}),
            "require_all": forms.CheckboxSelectMultiple(attrs={"class": "form-control"}),
            "require_any": forms.CheckboxSelectMultiple(attrs={"class": "form-control"}),
            "require_none": forms.CheckboxSelectMultiple(attrs={"class": "form-control"}),
        }

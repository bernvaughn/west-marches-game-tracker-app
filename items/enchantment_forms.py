"""Forms for managing item enchantments."""

from django import forms
from django.core.exceptions import ValidationError
from django.db.models.functions import Lower

from .models import Enchantment, ItemTag


class EnchantmentForm(forms.ModelForm):
    """Form for creating or editing an enchantment."""

    choices = forms.CharField(
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 4}),
        required=False,
        help_text="Enter choices one per line.",
    )

    class Meta:
        model = Enchantment
        fields = [
            "name_pattern",
            "flat_cp",
            "rarity",
            "description",
            "traits",
            "gm_details",
            "no_starting_equipment",
            "cannot_be_removed",
            "choice_label",
            "choices",
            "retired",
        ]
        widgets = {
            "name_pattern": forms.TextInput(attrs={"class": "form-control", "maxlength": 200}),
            "flat_cp": forms.NumberInput(attrs={"min": 0, "class": "form-control"}),
            "rarity": forms.Select(attrs={"class": "form-control"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "traits": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "gm_details": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
        }
        labels = {
            "name_pattern": "Name pattern (must contain {base} exactly once)",
            "flat_cp": "Flat price (copper per unit)",
            "rarity": "Rarity",
            "description": "Description",
            "traits": "Traits",
            "gm_details": "GM-only details",
            "no_starting_equipment": "Not allowed as starting equipment",
            "cannot_be_removed": "Cannot be removed",
            "choice_label": "Choice label",
            "choices": "Choices (one per line)",
            "retired": "Retired",
        }

    def __init__(self, club, *args, **kwargs):
        self.club = club
        super().__init__(*args, **kwargs)
        # Make name_pattern required
        self.fields["name_pattern"].required = True
        # Make flat_cp required
        self.fields["flat_cp"].required = True

    def clean_name_pattern(self):
        name_pattern = self.cleaned_data["name_pattern"].strip()
        if not name_pattern:
            raise forms.ValidationError("The name pattern cannot be blank.")
        
        # Check that {base} appears exactly once
        if name_pattern.count("{base}") != 1:
            raise forms.ValidationError("The pattern must contain {base} exactly once, for example '{base} +1'.")
        
        # Check that it's not just {base} alone
        if name_pattern.replace("{base}", "").strip() == "":
            raise forms.ValidationError("The pattern cannot be just '{base}' - it needs additional text.")
            
        return name_pattern

    def clean_choices(self):
        choices = self.cleaned_data.get("choices", [])
        # Handle string input from Textarea
        if isinstance(choices, str):
            choices = [c.strip() for c in choices.splitlines() if c.strip()]
        elif not isinstance(choices, list):
            raise forms.ValidationError("Choices must be a list.")
        # Remove empty/blank choices
        cleaned_choices = [c.strip() for c in choices if c.strip()]
        if not cleaned_choices:
            raise forms.ValidationError("At least one choice is required when choices are provided.")
        if len(set(c.lower() for c in cleaned_choices)) != len(cleaned_choices):
            raise forms.ValidationError("Choices must be unique, ignoring case.")
        if self.cleaned_data.get("choice_label") and not self.cleaned_data.get("choice_label").strip():
            raise forms.ValidationError("A choice label is required when choices exist.")
        return cleaned_choices

    def clean(self):
        cleaned = super().clean()
        # Check for duplicate {base} in pattern
        name_pattern = cleaned.get("name_pattern", "")
        if name_pattern.count("{base}") != 1:
            self.add_error("name_pattern", "The pattern must contain {base} exactly once.")
        return cleaned


def _post_clean(instance, cleaned_data):
    """Post-clean hook to handle flat_cp field."""
    # Set the flat_cp on the instance
    instance.flat_cp = cleaned_data.get("flat_cp", 0)
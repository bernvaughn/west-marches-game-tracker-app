"""Forms for play session settings."""

from django import forms
from django.forms import NumberInput

from .models import SessionSettings


class SessionSettingsForm(forms.ModelForm):
    """Form for editing session settings."""

    class Meta:
        model = SessionSettings
        fields = ["award_points", "rsvp_points", "new_character_points", "default_location"]
        widgets = {
            "award_points": NumberInput(attrs={"min": "0", "max": "10", "step": "1"}),
            "rsvp_points": NumberInput(attrs={"min": "0", "max": "10", "step": "1"}),
            "new_character_points": NumberInput(attrs={"min": "0", "max": "10", "step": "1"}),
        }
        help_texts = {
            "award_points": (
                "Whole downtime points per character that played. "
                "0 means no award. Past awards never change."
            ),
            "rsvp_points": (
                "Whole downtime points per active character for any answer to the next session. "
                "0 means no award."
            ),
            "new_character_points": (
                "Whole downtime points for each new character. "
                "0 means no starting points. Existing characters do not change."
            ),
            "default_location": (
                "Filled in on each new session form. You can change or clear it there. "
                "Existing sessions keep their location."
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.is_bound and self.add_prefix("rsvp_points") not in self.data:
            # Preserve the award for settings submissions that omit the new field.
            self.fields["rsvp_points"].required = False
        if self.is_bound and self.add_prefix("new_character_points") not in self.data:
            self.fields["new_character_points"].required = False

    def clean_rsvp_points(self):
        value = self.cleaned_data["rsvp_points"]
        return self.instance.rsvp_points if value is None else value

    def clean_new_character_points(self):
        value = self.cleaned_data["new_character_points"]
        return self.instance.new_character_points if value is None else value

    def clean_award_points(self):
        value = self.cleaned_data["award_points"]
        if not isinstance(value, int):
            raise forms.ValidationError("Award points must be a whole number.")
        if value < 0 or value > 10:
            raise forms.ValidationError("Award points must be between 0 and 10.")
        return value

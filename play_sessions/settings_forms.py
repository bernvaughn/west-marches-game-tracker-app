"""Forms for play session settings."""

from django import forms
from django.forms import NumberInput

from .models import SessionSettings

BONUS_HELP = (
    "Whole downtime points, given once per character. "
    "0 turns this bonus off. Bonuses already given do not change."
)


class SessionSettingsForm(forms.ModelForm):
    """Form for editing session settings."""

    class Meta:
        model = SessionSettings
        fields = [
            "award_points",
            "rsvp_points",
            "new_character_points",
            "appearance_bonus_points",
            "personality_bonus_points",
            "default_location",
        ]
        widgets = {
            "personality_bonus_points": NumberInput(attrs={"min": 0, "max": 5, "step": 1}),
            "appearance_bonus_points": NumberInput(attrs={"min": 0, "max": 5, "step": 1}),
            "award_points": NumberInput(attrs={"min": "0", "max": "10", "step": "1"}),
            "rsvp_points": NumberInput(attrs={"min": "0", "max": "10", "step": "1"}),
            "new_character_points": NumberInput(attrs={"min": "0", "max": "10", "step": "1"}),
        }
        help_texts = {
            "personality_bonus_points": BONUS_HELP,
            "appearance_bonus_points": BONUS_HELP,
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
        # Older forms omit newer settings. Leave those values on the instance.
        if self.is_bound:
            for name in (
                "rsvp_points",
                "new_character_points",
                "appearance_bonus_points",
                "personality_bonus_points",
            ):
                if self.add_prefix(name) not in self.data:
                    del self.fields[name]

    def clean_award_points(self):
        value = self.cleaned_data["award_points"]
        if not isinstance(value, int):
            raise forms.ValidationError("Award points must be a whole number.")
        if value < 0 or value > 10:
            raise forms.ValidationError("Award points must be between 0 and 10.")
        return value

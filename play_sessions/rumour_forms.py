"""Form for posting and editing a rumour."""

from django import forms

from map.models import Location
from quests.models import Quest

from .models import Rumour


class _LocationChoice(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return f"{obj.tile.map.name} – {obj.name}"


class RumourForm(forms.ModelForm):
    location = _LocationChoice(queryset=Location.objects.none(), required=False)

    class Meta:
        model = Rumour
        fields = ["text", "location", "quest"]
        labels = {
            "text": "Rumour",
            "location": "Map location (optional)",
            "quest": "Quest (optional)",
        }
        widgets = {"text": forms.Textarea(attrs={"maxlength": 140, "rows": 3})}

    def __init__(self, *args, club, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["location"].queryset = Location.objects.for_club(club).select_related(
            "tile__map"
        )
        self.fields["location"].label = "Map location (optional)"
        self.fields["quest"].queryset = Quest.objects.filter(club=club)
        self.fields["quest"].required = False

    def clean_text(self):
        return " ".join(self.cleaned_data["text"].split())

from django import forms

from . import services
from .rules import club_today


class GiveAchievementForm(forms.Form):
    title = forms.CharField(max_length=services.TITLE_MAX, label="Title")
    note = forms.CharField(
        max_length=services.NOTE_MAX,
        label="Note",
        widget=forms.Textarea(attrs={"rows": 2}),
        help_text="A short line, for example: Survived at 1 HP.",
    )
    earned_on = forms.DateField(
        required=False,
        label="Date",
        widget=forms.DateInput(attrs={"type": "date"}),
        help_text="Leave blank for today.",
    )

    def __init__(self, *args, club, **kwargs):
        super().__init__(*args, **kwargs)
        self.club = club
        self.fields["earned_on"].initial = club_today(club)
        for name in ("title", "note", "earned_on"):
            self.fields[name].widget.attrs.setdefault("class", "form-control")

    def clean_title(self):
        value = self.cleaned_data["title"].strip()
        if not value:
            raise forms.ValidationError("Enter a title.")
        return value

    def clean_note(self):
        value = self.cleaned_data["note"].strip()
        if not value:
            raise forms.ValidationError("Enter a note.")
        return value

    def clean_earned_on(self):
        day = self.cleaned_data.get("earned_on")
        if day and day > club_today(self.club):
            raise forms.ValidationError("The date cannot be in the future.")
        return day

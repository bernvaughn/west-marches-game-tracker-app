from django import forms

from play_sessions.core import club_today


class PickForm(forms.Form):
    """Date for a visit or credit. Characters are read from POST and club-filtered in the view."""

    date = forms.DateField(
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    )

    def __init__(self, *args, club, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["date"].initial = club_today(club)

"""Forms for scheduling play sessions."""

from django import forms
from django.core.exceptions import ValidationError

from . import core
from .services import default_location


class CancelReasonForm(forms.Form):
    """Optional plain-text reason shown to players when a session is cancelled."""

    reason = forms.CharField(
        max_length=300,
        required=False,
        strip=True,
        label="Reason",
        help_text="Optional. Players see this.",
        widget=forms.Textarea(attrs={"rows": 2, "maxlength": 300}),
    )


class SessionForm(forms.Form):
    """Form for creating or editing a play session.

    Constructor: (club, membership, instance=None, *args)
    """

    title = forms.CharField(max_length=200)
    date = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    start_time = forms.TimeField(widget=forms.TimeInput(attrs={"type": "time"}))
    end_time = forms.TimeField(widget=forms.TimeInput(attrs={"type": "time"}), required=False)
    location = forms.CharField(max_length=200, required=False)
    notes = forms.CharField(widget=forms.Textarea, required=False)

    def __init__(self, club, membership, instance=None, *args, **kwargs):
        self.club = club
        self.membership = membership
        self.instance = instance
        super().__init__(*args, **kwargs)
        self.fields["start_time"].help_text = f"Club time: {club.timezone}"

        if instance:
            # Edit: initial values from club local time
            starts_local = core.to_club_local(club, instance.starts_at)
            ends_local = core.to_club_local(club, instance.ends_at) if instance.ends_at else None
            self.fields["title"].initial = instance.title
            self.fields["date"].initial = starts_local.date()
            self.fields["start_time"].initial = starts_local.time()
            if ends_local:
                self.fields["end_time"].initial = ends_local.time()
            self.fields["location"].initial = instance.location
            self.fields["notes"].initial = instance.notes
        else:
            self.fields["location"].initial = default_location(club)

    def clean(self):
        cleaned = super().clean()
        start_time = cleaned.get("start_time")
        end_time = cleaned.get("end_time")

        if end_time and start_time and end_time <= start_time:
            raise ValidationError({"end_time": "End time must be after start time."})

        return cleaned

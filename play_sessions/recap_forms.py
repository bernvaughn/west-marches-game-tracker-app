"""Forms for the recap feature."""

from django import forms

from .models import PlaySession


class RecapForm(forms.ModelForm):
    """Form for editing a session's recap and GM notes."""

    class Meta:
        model = PlaySession
        fields = ["recap", "gm_notes"]
        widgets = {
            "recap": forms.Textarea(attrs={"rows": 8}),
            "gm_notes": forms.Textarea(attrs={"rows": 6}),
        }
        labels = {
            "recap": "Recap",
            "gm_notes": "GM notes",
        }
        help_texts = {
            "gm_notes": "Only game masters and club admins can see this",
        }


class TableRecapForm(forms.Form):
    """Form for editing one table's recap and, for managers, the session's GM notes."""

    table = forms.IntegerField(required=False, widget=forms.HiddenInput)
    recap = forms.CharField(required=False, label="Recap", widget=forms.Textarea(attrs={"rows": 8}))
    gm_notes = forms.CharField(
        label="GM notes",
        required=False,
        widget=forms.Textarea(attrs={"rows": 6}),
        help_text="Only game masters and club admins can see this",
    )

    gm_notes_seen = forms.CharField(required=False, strip=False, widget=forms.HiddenInput)

    def __init__(self, *args, table, show_notes, **kwargs):
        super().__init__(*args, **kwargs)
        self.initial["table"] = table.pk
        if not show_notes:
            del self.fields["gm_notes"]
            del self.fields["gm_notes_seen"]

"""Form for one pick card."""

from django import forms

from character_options import rules


class PickForm(forms.Form):
    """Pick one allowed value for one slot, with an optional note."""

    def __init__(self, *args, allowed, kind, **kwargs):
        super().__init__(*args, **kwargs)
        self._allowed = {a.key: a for a in allowed}
        options = [(a.key, a.label) for a in allowed]
        if kind == "feat":
            self.fields["value"] = forms.ChoiceField(
                choices=[("", "Choose a feat")] + options, label="Feat"
            )
        else:
            self.fields["value"] = forms.ChoiceField(
                choices=options, widget=forms.RadioSelect, label="Your pick"
            )
        self.fields["note"] = forms.CharField(
            max_length=rules.NOTE_MAX, required=False, label="Note (optional)"
        )

    def cleaned_value(self):
        """Return the allowed value object for the chosen key."""
        return self._allowed[self.cleaned_data["value"]].value

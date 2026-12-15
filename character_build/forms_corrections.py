"""Form for a game master or club admin to correct a pick."""

from django import forms

from character_options import rules

from .choices import allowed_values


def pick_key(pick):
    """Return the form key of a pick: a skill key or the pk of the picked row."""
    if pick is None:
        return ""
    if pick.skill:
        return pick.skill
    picked = pick.feat_id or pick.option_id or pick.subclass_id
    return str(picked) if picked else ""


class CorrectPickForm(forms.Form):
    """Choose a new value for one slot, with an optional note."""

    value = forms.ChoiceField(label="Value")
    note = forms.CharField(label="Note", max_length=rules.NOTE_MAX, required=False)

    def __init__(self, data=None, *, character, feature, slot, build, pick=None):
        super().__init__(data)
        self.allowed = allowed_values(character, feature, slot=slot, build=build)
        self.fields["value"].choices = [(a.key, a.label) for a in self.allowed]
        if pick is not None:
            self.fields["value"].initial = pick_key(pick)
            self.fields["note"].initial = pick.note

    def cleaned_value(self):
        """Return the allowed value object for the chosen key."""
        key = self.cleaned_data["value"]
        return next(a.value for a in self.allowed if a.key == key)

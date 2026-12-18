"""Forms of the ability scores page."""

from django import forms
from django.core.exceptions import ValidationError

from character_options import rules as option_rules

from . import ability_methods


class AssignForm(forms.Form):
    """Six ability fields for one method, and a note for anyone but the owner."""

    def __init__(self, data=None, *, method, numbers=None, rules, need_note=False):
        super().__init__(data)
        self.method = method
        self.numbers = list(numbers or [])
        self.rules = rules
        self.use_required_attribute = False
        labels = {key: label for key, _short, label in option_rules.ABILITIES}
        for key in ability_methods.ability_keys():
            self.fields[key] = self._field(labels[key])
        self.fields["note"] = forms.CharField(
            max_length=option_rules.NOTE_MAX,
            required=need_note,
            label="Note",
            help_text="Say why you change these scores." if need_note else "",
        )
        if not need_note:
            self.fields["note"].widget = forms.HiddenInput()
        for field in self.fields.values():
            if not isinstance(field.widget, forms.HiddenInput):
                css = "form-select" if isinstance(field.widget, forms.Select) else "form-control"
                field.widget.attrs["class"] = css

    def _field(self, label):
        if self.method in ("roll", "array"):
            source = self.numbers if self.method == "roll" else ability_methods.STANDARD_ARRAY
            options = [(str(n), str(n)) for n in sorted(set(source), reverse=True)]
            return forms.ChoiceField(
                choices=[("", "Choose a number"), *options], label=label, required=True
            )
        if self.method == "point_buy":
            low, high = ability_methods.POINT_RANGE
            return forms.IntegerField(
                min_value=low, max_value=high, initial=low, label=label, required=True
            )
        low, high = ability_methods.FREE_RANGE
        return forms.IntegerField(
            min_value=low,
            max_value=high,
            label=label,
            required=True,
            help_text="Before any bonus",
        )

    def clean(self):
        cleaned = super().clean()
        scores = self.scores()
        if len(scores) != len(ability_methods.ability_keys()) or self.errors:
            return cleaned
        roll = _FakeRoll(self.numbers) if self.method == "roll" and self.numbers else None
        try:
            ability_methods.validate(self.method, scores, rules=self.rules, roll=roll)
        except ValidationError as exc:
            for message in exc.messages:
                self.add_error(None, message)
        return cleaned

    def scores(self):
        """Return ability key to int, for the fields that cleaned."""
        out = {}
        for key in ability_methods.ability_keys():
            value = self.cleaned_data.get(key)
            if value not in (None, ""):
                out[key] = int(value)
        return out

    def spent(self):
        """Return the points a bound point buy form spends, or None."""
        if self.method != "point_buy" or not self.is_bound:
            return None
        values = {}
        for key in ability_methods.ability_keys():
            raw = (self.data.get(key) or "").strip()
            if raw.isdigit():
                values[key] = int(raw)
        return ability_methods.point_cost(values)


class _FakeRoll:
    """Carries the totals of a roll to ``ability_methods.validate``."""

    def __init__(self, totals):
        self.totals = list(totals)


class NoteForm(forms.Form):
    """One note, for a roll again or an undo by someone who is not the owner."""

    note = forms.CharField(max_length=option_rules.NOTE_MAX, required=False)

    def __init__(self, data=None, *, need_note=False):
        super().__init__(data)
        self.fields["note"].required = need_note

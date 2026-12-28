"""Forms of the ability scores page."""

from collections import Counter

from django import forms
from django.core.exceptions import ValidationError

from character_options import rules as option_rules

from . import ability_methods

_NUMBER_WORDS = {2: "two", 3: "three", 4: "four", 5: "five", 6: "six"}


class ScoreSelect(forms.Select):
    """A select of numbers that says how many of each number are left."""

    def __init__(self, *, totals, used, attrs=None):
        super().__init__(attrs)
        self.totals = totals
        self.used = used

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex, attrs)
        try:
            number = int(value)
        except (TypeError, ValueError):
            return option
        total = self.totals.get(number, 0)
        left = max(0, total - self.used.get(number, 0))
        option["label"] = f"{number} ({left} left)"
        option["attrs"]["data-wm-total"] = str(total)
        if left == 0 and not selected:
            option["attrs"]["disabled"] = True
        return option


class AssignForm(forms.Form):
    """Six ability fields for one method, and a note for anyone but the owner."""

    def __init__(self, data=None, *, method, numbers=None, rules, need_note=False):
        super().__init__(data)
        self.method = method
        self.numbers = list(numbers or [])
        self.rules = rules
        self.use_required_attribute = False
        self.totals = Counter()
        self.used = Counter()
        if method in ("roll", "array"):
            source = self.numbers if method == "roll" else ability_methods.STANDARD_ARRAY
            self.totals = Counter(source)
            if self.is_bound:
                for key in ability_methods.ability_keys():
                    raw = (self.data.get(key) or "").strip()
                    if raw.isdigit():
                        self.used[int(raw)] += 1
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
                choices=[("", "Choose a number"), *options],
                label=label,
                required=True,
                widget=ScoreSelect(totals=self.totals, used=self.used),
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
        blocked = bool(self.errors)
        scores = self.scores()
        self._check_over_use()
        if len(scores) != len(ability_methods.ability_keys()) or blocked:
            return cleaned
        roll = _FakeRoll(self.numbers) if self.method == "roll" and self.numbers else None
        try:
            ability_methods.validate(self.method, scores, rules=self.rules, roll=roll)
        except ValidationError as exc:
            for message in exc.messages:
                self.add_error(None, message)
        return cleaned

    def _check_over_use(self):
        """Add one field error per number used too often, on the first field past the limit."""
        if self.method not in ("roll", "array"):
            return
        for number, count in self.used.items():
            total = self.totals.get(number, 0)
            if total == 0 or count <= total:
                continue
            word = _NUMBER_WORDS.get(total, str(total))
            message = f"You have only {'one' if total == 1 else word} {number}" + (
                "." if total == 1 else "s."
            )
            seen = 0
            for key in ability_methods.ability_keys():
                if (self.data.get(key) or "").strip() == str(number):
                    seen += 1
                    if seen > total:
                        self.add_error(key, message)
                        break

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

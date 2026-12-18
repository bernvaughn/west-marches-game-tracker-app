"""Forms of the hit points page."""

from django import forms

from character_options import rules

from . import hit_points
from .forms_abilities import NoteForm

__all__ = ["ChooseForm", "NoteForm", "SetForm"]


def field_name(lv):
    return f"lv_{lv.character_class.pk}_{lv.class_level}"


class ChooseForm(forms.Form):
    """One radio group per level: roll the die or take the fixed value."""

    def __init__(self, data=None, *, levels, methods, prefix=None):
        super().__init__(data, prefix=prefix)
        self.use_required_attribute = False
        self.levels = list(levels)
        self.names = {}
        for lv in self.levels:
            options = []
            if "roll" in methods:
                options.append(("roll", f"Roll d{lv.die}"))
            if "fixed" in methods:
                options.append(("fixed", f"Take {hit_points.fixed_value(lv.die)}"))
            name = field_name(lv)
            self.names[name] = lv
            self.fields[name] = forms.ChoiceField(
                choices=options,
                widget=forms.RadioSelect,
                required=True,
                label=f"{lv.class_name} level {lv.class_level}",
                initial=options[0][0] if len(options) == 1 else None,
            )

    def picks(self):
        """Return (class, class level, method) for each level."""
        return [
            (lv.character_class, lv.class_level, self.cleaned_data[name])
            for name, lv in self.names.items()
        ]


class SetForm(forms.Form):
    """A staff value for one level, with a note."""

    level = forms.ChoiceField(label="Level")
    value = forms.IntegerField(min_value=1, label="Hit points")
    note = forms.CharField(max_length=rules.NOTE_MAX, label="Note")

    def __init__(self, data=None, *, levels):
        super().__init__(data)
        self.use_required_attribute = False
        self.by_key = {}
        options = []
        for lv in levels:
            key = f"{lv.character_class.pk}:{lv.class_level}"
            self.by_key[key] = lv
            options.append((key, f"{lv.class_name} level {lv.class_level} (d{lv.die})"))
        self.fields["level"].choices = options
        for name, field in self.fields.items():
            field.widget.attrs["class"] = "form-select" if name == "level" else "form-control"

    def target(self):
        return self.by_key[self.cleaned_data["level"]]

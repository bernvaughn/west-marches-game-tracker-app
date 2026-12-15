"""Form for the Classes page: one level per class, an optional new class, a note."""

from django import forms

from character_options.models import CharacterClass

from . import classes

LEVEL_MAX = classes.MAX_LEVEL


class ClassLevelsForm(forms.Form):
    note = forms.CharField(
        required=False,
        max_length=200,
        label="Note (optional)",
        widget=forms.Textarea(attrs={"rows": 2}),
    )

    def __init__(self, data=None, *, character, allow_add):
        self.character = character
        self.rows = classes.class_rows(character)
        super().__init__(data)
        self.class_fields = []
        for row in self.rows:
            if row.is_first:
                name = "level_first"
                field = forms.IntegerField(min_value=1, max_value=LEVEL_MAX, initial=row.level)
                label = row.name + ("" if row.character_class else " (custom)")
            else:
                name = f"level_{row.character_class.pk}"
                field = forms.IntegerField(
                    min_value=0,
                    max_value=LEVEL_MAX,
                    initial=row.level,
                    help_text="0 removes this class.",
                )
                label = row.name
            field.label = label
            self.fields[name] = field
            self.class_fields.append((row, self[name]))
        self.can_add = False
        if allow_add:
            taken = {r.character_class.pk for r in self.rows if r.character_class is not None}
            queryset = CharacterClass.objects.filter(club=character.club, is_active=True).exclude(
                pk__in=taken
            )
            if queryset.exists():
                self.can_add = True
                self.fields["add_class"] = forms.ModelChoiceField(
                    queryset=queryset.order_by("name"),
                    required=False,
                    label="Add a class",
                    empty_label="No new class",
                )
                self.fields["add_level"] = forms.IntegerField(
                    required=False, min_value=1, max_value=LEVEL_MAX, initial=1, label="Levels"
                )
        self.order_fields([*(n for n in self.fields if n != "note"), "note"])
        for field in self.fields.values():
            field.widget.attrs["class"] = (
                "form-select" if isinstance(field.widget, forms.Select) else "form-control"
            )

    def clean(self):
        data = super().clean()
        if data.get("add_class") and not data.get("add_level"):
            self.add_error("add_level", "Enter the levels in the new class.")
        return data

    def levels(self):
        """Return the dict that ``classes.set_class_levels`` takes."""
        data = self.cleaned_data
        result = {}
        for row, bound in self.class_fields:
            result[None if row.is_first else row.character_class.pk] = data[bound.name]
        if data.get("add_class"):
            result[data["add_class"].pk] = data["add_level"]
        return result

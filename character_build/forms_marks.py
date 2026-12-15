"""Form for manual proficiency marks."""

from django import forms
from django.db import transaction
from django.utils import timezone

from character_options import rules

from . import build
from .models import ProficiencyMark

NONE = "none"
SAVE_CHOICES = [(NONE, "None"), ("proficient", "Proficient")]
SKILL_CHOICES = [(NONE, "None"), ("proficient", "Proficient"), ("expertise", "Expertise")]


class ProficiencyMarksForm(forms.Form):
    """One level and one note for each save and skill."""

    def __init__(self, *args, character, **kwargs):
        super().__init__(*args, **kwargs)
        self.character = character
        existing = {(m.kind, m.key): m for m in ProficiencyMark.objects.filter(character=character)}
        self._auto = self._auto_sources(character)
        self._groups = []
        for kind, items, choices in (
            (ProficiencyMark.Kind.SAVE, [(k, lbl) for k, lbl in rules.SAVES], SAVE_CHOICES),
            (ProficiencyMark.Kind.SKILL, [(k, lbl) for k, lbl, _a in rules.SKILLS], SKILL_CHOICES),
        ):
            names = []
            for key, label in items:
                mark = existing.get((kind, key))
                level_name = f"{kind}_{key}"
                note_name = f"{kind}_{key}_note"
                self.fields[level_name] = forms.ChoiceField(
                    label=label,
                    choices=choices,
                    required=False,
                    initial=mark.level if mark else NONE,
                    widget=forms.Select(attrs={"class": "form-select form-select-sm"}),
                )
                self.fields[note_name] = forms.CharField(
                    label=f"{label} note",
                    max_length=rules.NOTE_MAX,
                    required=False,
                    initial=mark.note if mark else "",
                    widget=forms.TextInput(attrs={"class": "form-control form-control-sm"}),
                )
                names.append((kind, key, level_name, note_name))
            self._groups.append((kind, names))

    @staticmethod
    def _auto_sources(character):
        profs = build.proficiencies(character)
        auto = {}
        for key, sp in profs.skills.items():
            src = [s for s in sp.sources if s != build.MARKED_BY_HAND]
            if src:
                auto[("skill", key)] = src
        for key, sources in profs.saves.items():
            src = [s for s in sources if s != build.MARKED_BY_HAND]
            if src:
                auto[("save", key)] = src
        return auto

    def groups(self):
        """Return (legend, rows) for the template. A row is a dict of bound fields."""
        out = []
        for kind, names in self._groups:
            legend = "Saving throws" if kind == "save" else "Skills"
            rows = [
                {
                    "level": self[level_name],
                    "note": self[note_name],
                    "auto": self._auto.get((k, key), []),
                }
                for k, key, level_name, note_name in names
            ]
            out.append((legend, rows))
        return out

    def clean(self):
        data = super().clean()
        for _kind, names in self._groups:
            for _k, _key, level_name, note_name in names:
                level = data.get(level_name) or NONE
                if level == NONE and data.get(note_name):
                    self.add_error(note_name, "Choose proficient or expertise to keep a note.")
        return data

    @transaction.atomic
    def save(self, character, by):
        existing = {(m.kind, m.key): m for m in ProficiencyMark.objects.filter(character=character)}
        for kind, names in self._groups:
            for _k, key, level_name, note_name in names:
                level = self.cleaned_data.get(level_name) or NONE
                note = self.cleaned_data.get(note_name) or ""
                mark = existing.get((kind, key))
                if level == NONE:
                    if mark is not None:
                        mark.delete()
                elif mark is None:
                    ProficiencyMark.objects.create(
                        character=character, kind=kind, key=key, level=level, note=note, by=by
                    )
                elif (mark.level, mark.note) != (level, note):
                    mark.level, mark.note, mark.by, mark.at = level, note, by, timezone.now()
                    mark.save()

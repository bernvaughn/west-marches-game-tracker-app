"""The club admin form for a spell."""

from django import forms
from django.core.exceptions import ValidationError

from character_options import rules
from character_options.editions import BOTH, clash_q, edition_q
from character_options.forms import edition_field
from character_options.forms_features import format_level_table, parse_level_table
from character_options.models import CharacterClass
from character_options.srd_edits import note_srd_edit
from spells.models import FeatureSpell, Spell, clean_classes

LEVEL_CHOICES = [(0, "Cantrip")] + [(n, f"Level {n}") for n in range(1, 10)]
SCALING_HELP = "First line: Level | Damage. Then one line each, such as 5 | 2d10."


class SpellForm(forms.ModelForm):
    """Add or edit a spell. Only the name and the level are required."""

    edition = edition_field()
    level = forms.TypedChoiceField(
        choices=LEVEL_CHOICES,
        coerce=int,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    classes = forms.ModelMultipleChoiceField(
        queryset=CharacterClass.objects.none(),
        widget=forms.CheckboxSelectMultiple,
        required=False,
    )
    scaling_table = forms.CharField(
        required=False,
        label="Scaling table",
        help_text=SCALING_HELP,
        widget=forms.Textarea(attrs={"class": "form-control font-monospace", "rows": 4}),
    )

    class Meta:
        model = Spell
        fields = [
            "name",
            "edition",
            "level",
            "school",
            "casting_time",
            "range",
            "verbal",
            "somatic",
            "material",
            "duration",
            "concentration",
            "ritual",
            "classes",
            "attack",
            "save_ability",
            "damage_dice",
            "damage_type",
            "description",
            "scaling_by",
            "scaling_table",
            "scaling_text",
        ]
        labels = {"save_ability": "Save", "damage_dice": "Damage dice"}
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "school": forms.Select(attrs={"class": "form-select"}),
            "casting_time": forms.TextInput(attrs={"class": "form-control"}),
            "range": forms.TextInput(attrs={"class": "form-control"}),
            "verbal": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "somatic": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "material": forms.TextInput(attrs={"class": "form-control"}),
            "duration": forms.TextInput(attrs={"class": "form-control"}),
            "concentration": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "ritual": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "attack": forms.Select(attrs={"class": "form-select"}),
            "save_ability": forms.Select(attrs={"class": "form-select"}),
            "damage_dice": forms.TextInput(attrs={"class": "form-control"}),
            "damage_type": forms.Select(attrs={"class": "form-select"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 8}),
            "scaling_by": forms.Select(attrs={"class": "form-select"}),
            "scaling_text": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
        }

    def __init__(self, *args, club, **kwargs):
        super().__init__(*args, **kwargs)
        self.club = club
        self.fields["classes"].queryset = CharacterClass.objects.for_club(club)
        if not self.is_bound:
            self.initial["scaling_table"] = format_level_table(self.instance.scaling_table)

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        if not name:
            raise forms.ValidationError("Name is required.")
        return name

    def clean_scaling_table(self):
        return parse_level_table(self.cleaned_data.get("scaling_table", ""))

    def clean_classes(self):
        classes = self.cleaned_data["classes"]
        try:
            clean_classes(self.club, classes)
        except ValidationError as exc:
            raise forms.ValidationError(exc.message_dict["classes"]) from exc
        return classes

    def clean(self):
        data = super().clean()
        name = data.get("name")
        if name and "name" not in self.errors:
            taken = Spell.objects.for_club(self.club).filter(
                clash_q(data.get("edition") or BOTH), name__iexact=name
            )
            if self.instance.pk:
                taken = taken.exclude(pk=self.instance.pk)
            if taken.exists():
                self.add_error("name", f"A spell named {name} already exists.")
        return data

    def save(self, commit=True):
        obj = super().save(commit=False)
        if not obj.pk:
            obj.club = self.club
        if commit:
            note_srd_edit(obj)
            obj.save()
            self.save_m2m()
        return obj


DUPLICATE_GRANT = "This feature already grants that spell."


class FeatureSpellForm(forms.ModelForm):
    class Meta:
        model = FeatureSpell
        fields = ["spell", "option", "level", "always_prepared"]
        labels = {"level": "Class level"}
        widgets = {
            "spell": forms.Select(attrs={"class": "form-select"}),
            "option": forms.Select(attrs={"class": "form-select"}),
            "level": forms.NumberInput(attrs={"class": "form-control"}),
            "always_prepared": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def __init__(self, *args, feature, **kwargs):
        super().__init__(*args, auto_id="id_grant_%s", **kwargs)
        self.instance.feature = feature
        self.initial.update(level=feature.level, always_prepared=True)
        if feature.species_id is not None:
            self.fields["level"].label = "Character level"
            del self.fields["always_prepared"]
            self.instance.always_prepared = True
        option = self.fields["option"]
        option.queryset = feature.options.filter(is_active=True)
        option.empty_label = "The feature itself"
        if not option.queryset.exists():
            option.widget = forms.HiddenInput()
        self.fields["spell"].queryset = (
            Spell.objects.for_club(feature.club)
            .filter(edition_q(feature.edition), is_active=True)
            .order_by("level", "name")
        )
        self.fields["level"].widget.attrs.update(min=feature.level, max=rules.LEVEL_MAX)

    def clean(self):
        cleaned = super().clean()
        spell = cleaned.get("spell")
        option = cleaned.get("option")
        if spell and "option" in cleaned and self.duplicate_exists(spell, option):
            self.add_error("spell", DUPLICATE_GRANT)
        return cleaned

    def duplicate_exists(self, spell, option):
        return self.instance.feature.spell_grants.filter(spell=spell, option=option).exists()

"""Forms for club subclasses and feats."""

from django import forms
from django.db.models import Max

from character_options import rules
from character_options.editions import BOTH, clash_q
from character_options.forms import edition_field
from character_options.forms_effects import EffectFormSet
from character_options.models import CharacterClass, Feat, Subclass
from character_options.srd_edits import note_srd_edit


def _next_sort_order(queryset):
    return (queryset.aggregate(top=Max("sort_order"))["top"] or 0) + 10


class SubclassForm(forms.ModelForm):
    """Add or edit a subclass of one class."""

    class Meta:
        model = Subclass
        fields = ["name", "edition", "description", "spell_list_class"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 5}),
            "spell_list_class": forms.Select(attrs={"class": "form-select"}),
        }
        labels = {"spell_list_class": "Spell list"}
        help_texts = {"spell_list_class": "For example, Eldritch Knight uses the Wizard list."}

    edition = edition_field()

    def __init__(self, *args, club, character_class, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["spell_list_class"].queryset = CharacterClass.objects.for_club(club).exclude(
            pk=character_class.pk
        )
        self.fields["spell_list_class"].empty_label = "The class's own list"
        self.club = club
        self.character_class = character_class

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        if not name:
            raise forms.ValidationError("Name is required.")
        return name

    def clean(self):
        data = super().clean()
        name = data.get("name")
        if name and "name" not in self.errors:
            taken = Subclass.objects.for_club(self.club).filter(
                clash_q(data.get("edition") or BOTH),
                character_class=self.character_class,
                name__iexact=name,
            )
            if self.instance.pk:
                taken = taken.exclude(pk=self.instance.pk)
            if taken.exists():
                self.add_error("name", f"A subclass named {name} already exists in this class.")
        return data

    def save(self, commit=True):
        obj = super().save(commit=False)
        if not obj.pk:
            obj.club = self.club
            obj.character_class = self.character_class
            obj.sort_order = _next_sort_order(
                Subclass.objects.for_club(self.club).filter(character_class=self.character_class)
            )
        if commit:
            is_new = obj._state.adding
            note_srd_edit(obj)
            obj.save()
            if is_new:
                from character_options.services import ensure_subclass_choice

                ensure_subclass_choice(self.character_class)
        return obj


class FeatForm(forms.ModelForm):
    """Add or edit a feat."""

    class Meta:
        model = Feat
        fields = ["name", "edition", "category", "prerequisite", "repeatable", "description"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "category": forms.Select(attrs={"class": "form-select"}, choices=rules.FEAT_CATEGORIES),
            "prerequisite": forms.TextInput(attrs={"class": "form-control"}),
            "repeatable": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 5}),
        }

    edition = edition_field()

    def __init__(self, *args, club, **kwargs):
        super().__init__(*args, **kwargs)
        self.club = club
        self.effects_formset = EffectFormSet(
            self.data or None, effects=self.instance.effects, prefix="effects"
        )

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        if not name:
            raise forms.ValidationError("Name is required.")
        return name

    def clean(self):
        data = super().clean()
        effects = self.effects_formset.collect(source_kind="feat")
        if effects is None:
            self.add_error(None, "Fix the effects below.")
        else:
            self.instance.effects = effects
        name = data.get("name")
        if name and "name" not in self.errors:
            taken = Feat.objects.for_club(self.club).filter(
                clash_q(data.get("edition") or BOTH), name__iexact=name
            )
            if self.instance.pk:
                taken = taken.exclude(pk=self.instance.pk)
            if taken.exists():
                self.add_error("name", f"A feat named {name} already exists.")
        return data

    def save(self, commit=True):
        obj = super().save(commit=False)
        if not obj.pk:
            obj.club = self.club
            obj.sort_order = _next_sort_order(Feat.objects.for_club(self.club))
        if commit:
            note_srd_edit(obj)
            obj.save()
        return obj

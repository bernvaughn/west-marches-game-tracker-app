"""Forms for club subclasses and feats."""

from django import forms
from django.db.models import Max

from character_options import rules
from character_options.models import Feat, Subclass


def _next_sort_order(queryset):
    return (queryset.aggregate(top=Max("sort_order"))["top"] or 0) + 10


class SubclassForm(forms.ModelForm):
    """Add or edit a subclass of one class."""

    class Meta:
        model = Subclass
        fields = ["name", "description"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 5}),
        }

    def __init__(self, *args, club, character_class, **kwargs):
        super().__init__(*args, **kwargs)
        self.club = club
        self.character_class = character_class

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        if not name:
            raise forms.ValidationError("Name is required.")
        taken = Subclass.objects.for_club(self.club).filter(
            character_class=self.character_class, name__iexact=name
        )
        if self.instance.pk:
            taken = taken.exclude(pk=self.instance.pk)
        if taken.exists():
            raise forms.ValidationError(f"A subclass named {name} already exists in this class.")
        return name

    def save(self, commit=True):
        obj = super().save(commit=False)
        if not obj.pk:
            obj.club = self.club
            obj.character_class = self.character_class
            obj.sort_order = _next_sort_order(
                Subclass.objects.for_club(self.club).filter(character_class=self.character_class)
            )
        if commit:
            obj.save()
        return obj


class FeatForm(forms.ModelForm):
    """Add or edit a feat."""

    class Meta:
        model = Feat
        fields = ["name", "category", "prerequisite", "repeatable", "description"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "category": forms.Select(attrs={"class": "form-select"}, choices=rules.FEAT_CATEGORIES),
            "prerequisite": forms.TextInput(attrs={"class": "form-control"}),
            "repeatable": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 5}),
        }

    def __init__(self, *args, club, **kwargs):
        super().__init__(*args, **kwargs)
        self.club = club

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        if not name:
            raise forms.ValidationError("Name is required.")
        taken = Feat.objects.for_club(self.club).filter(name__iexact=name)
        if self.instance.pk:
            taken = taken.exclude(pk=self.instance.pk)
        if taken.exists():
            raise forms.ValidationError(f"A feat named {name} already exists.")
        return name

    def save(self, commit=True):
        obj = super().save(commit=False)
        if not obj.pk:
            obj.club = self.club
            obj.sort_order = _next_sort_order(Feat.objects.for_club(self.club))
        if commit:
            obj.save()
        return obj

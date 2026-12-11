"""Forms for managing item tags."""

from django import forms
from django.db import IntegrityError

from .models import ItemTag


class ItemTagForm(forms.ModelForm):
    """Form for creating or renaming an item tag."""

    class Meta:
        model = ItemTag
        fields = ["name"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control", "maxlength": 40}),
        }
        labels = {
            "name": "Tag name",
        }

    def __init__(self, club, *args, **kwargs):
        self.club = club
        super().__init__(*args, **kwargs)
        # Make the field not required so we can validate in clean_name
        self.fields["name"].required = False

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        if not name:
            raise forms.ValidationError("Tag name cannot be blank.")
        if len(name) > 40:
            raise forms.ValidationError("Tag name cannot exceed 40 characters.")
        # Check for case-insensitive duplicate in the same club
        qs = ItemTag.objects.filter(club=self.club, name__iexact=name)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError("A tag with this name already exists.")
        return name

    def save(self, commit=True):
        try:
            return super().save(commit=commit)
        except IntegrityError:
            # Race condition: another request created the same name
            self.add_error("name", "A tag with this name already exists.")
            raise
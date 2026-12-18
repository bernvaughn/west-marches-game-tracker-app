"""Forms for managing item tags."""

from django import forms

from .models import ItemTag, normalize_tag_name
from .traits import PALETTE, default_color


class ItemTagForm(forms.ModelForm):
    """Form for creating or renaming an item tag."""

    class Meta:
        model = ItemTag
        fields = ["name", "color"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control", "maxlength": 40}),
        }
        labels = {
            "name": "Tag name",
        }

    color = forms.ChoiceField(required=False, widget=forms.RadioSelect, label="Colour")

    def __init__(self, club, *args, **kwargs):
        self.club = club
        super().__init__(*args, **kwargs)
        name = ""
        if self.is_bound:
            name = (self.data.get(self.add_prefix("name")) or "").strip()
        if not name and self.instance.pk:
            name = self.instance.name
        self.default_color = default_color(name) if name else None
        labels = dict(PALETTE)
        default_label = labels[self.default_color] if self.default_color else "from the tag name"
        self.fields["color"].choices = [("", f"Default ({default_label})")] + PALETTE
        # Make the field not required so we can validate in clean_name
        self.fields["name"].required = False

    def clean_name(self):
        name = normalize_tag_name(self.cleaned_data["name"])
        if not name:
            raise forms.ValidationError("Tag name cannot be blank.")
        if len(name) > 40:
            raise forms.ValidationError("Tag name cannot exceed 40 characters.")
        # Check for a duplicate in the same club (name is already normalized).
        qs = ItemTag.objects.filter(club=self.club, name=name)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError("A tag with this name already exists.")
        return name

    def save(self, commit=True):
        self.instance.club = self.club
        return super().save(commit=commit)

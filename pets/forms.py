"""Forms for pets."""

from django import forms

from pets.models import Pet, BOON_MAX, KIND_MAX, NAME_MAX, SYMBOL_MAX


class PetFieldsForm(forms.ModelForm):
    """Shared fields for awarding and editing a pet.

    ``Meta.fields`` is kept as a class attribute list so award and edit forms
    can extend it.
    """

    class Meta:
        model = Pet
        fields = ["name", "kind", "symbol", "description", "boon", "value_cp"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["value_cp"].label = "Value (cp)"

    def clean_name(self):
        return self.cleaned_data.get("name", "").strip()

    def clean_kind(self):
        return self.cleaned_data.get("kind", "").strip()

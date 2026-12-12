"""Forms for importing spell scrolls."""
from django import forms
from django.forms import MultipleChoiceField, IntegerField


class SpellScrollImportForm(forms.Form):
    spell_levels = MultipleChoiceField(
        choices=[(i, i) for i in range(4)],
        widget=forms.CheckboxSelectMultiple,
        required=False,
    )
    price_0 = IntegerField(required=False)
    price_1 = IntegerField(required=False)
    price_2 = IntegerField(required=False)
    price_3 = IntegerField(required=False)

    def clean(self):
        cleaned_data = super().clean()
        levels = cleaned_data.get("spell_levels", [])
        prices = [
            cleaned_data.get("price_0"),
            cleaned_data.get("price_1"),
            cleaned_data.get("price_2"),
            cleaned_data.get("price_3"),
        ]

        # Ensure all levels have prices
        for level, price in zip(levels, prices):
            if price is None:
                raise forms.ValidationError(f"Price for level {level} is required.")

        return cleaned_data
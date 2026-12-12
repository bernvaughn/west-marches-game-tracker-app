"""Forms for importing spell scrolls."""
from django import forms
from django.forms import MultipleChoiceField, IntegerField
from items.rarety import Rarity
from items.magic_types import MagicType, MagicTypeChoices


class SpellScrollImportForm(forms.Form):
    levels = MultipleChoiceField(
        choices=[(i, i) for i in range(10)],
        widget=forms.SelectMultiple(attrs={"size": 5}),
        required=True,
    )
    price_0 = IntegerField(required=False)
    price_1 = IntegerField(required=False)
    price_2 = IntegerField(required=False)
    price_3 = IntegerField(required=False)
    price_4 = IntegerField(required=False)
    price_5 = IntegerField(required=False)
    price_6 = IntegerField(required=False)
    price_7 = IntegerField(required=False)
    price_8 = IntegerField(required=False)
    price_9 = IntegerField(required=False)

    def clean(self):
        cleaned_data = super().clean()
        levels = cleaned_data.get("levels")
        prices = [cleaned_data.get(f"price_{i}") for i in range(10)]

        # Ensure all levels have prices
        for level, price in zip(levels, prices):
            if price is None:
                raise forms.ValidationError(f"Price for level {level} is required.")

        # Ensure all prices are integers
        for i, price in enumerate(prices):
            if price is not None and not isinstance(price, int):
                raise forms.ValidationError(f"Price for level {i} must be an integer.")

        return cleaned_data

    def get_prices_cp(self) -> list[int]:
        """Convert prices from gp to copper pieces (gp * 100)."""
        prices = [
            self.cleaned_data.get(f"price_{i}")
            for i in range(10)
        ]
        return [int(price) * 100 for price in prices if price is not None]
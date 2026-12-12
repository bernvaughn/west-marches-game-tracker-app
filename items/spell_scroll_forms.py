"""Forms for importing spell scrolls."""
from django import forms
from django.forms import MultipleChoiceField, IntegerField
from items.models import Item, ItemTag
from items.rarety import Rarity
from items.magic_types import MagicType, MagicTypeChoices

class SpellScrollImportForm(forms.Form):
    """Form for importing spell scrolls."""
    levels = MultipleChoiceField(
        choices=[(i, i) for i in range(10)],  # 0-9
        widget=forms.SelectMultiple(attrs={"class": "form-control w-100"}),
        min_widget_count=1,
        required=True,
        help_text="Select spell levels to import (0-9). At least one level must be selected.",
    )
    price_0 = IntegerField(
        min_value=0,
        initial=30,
        label="Cantrip (gp)",
        widget=forms.NumberInput(attrs={"class": "form-control"}),
        help_text="Price per cantrip scroll in gold pieces.",
    )
    price_1 = IntegerField(
        min_value=0,
        initial=50,
        label="Level 1 (gp)",
        widget=forms.NumberInput(attrs={"class": "form-control"}),
        help_text="Price per level 1 scroll in gold pieces.",
    )
    price_2 = IntegerField(
        min_value=0,
        initial=200,
        label="Level 2 (gp)",
        widget=forms.NumberInput(attrs={"class": "form-control"}),
        help_text="Price per level 2 scroll in gold pieces.",
    )
    price_3 = IntegerField(
        min_value=0,
        initial=300,
        label="Level 3 (gp)",
        widget=forms.NumberInput(attrs={"class": "form-control"}),
        help_text="Price per level 3 scroll in gold pieces.",
    )
    price_4 = IntegerField(
        min_value=0,
        initial=2000,
        label="Level 4 (gp)",
        widget=forms.NumberInput(attrs={"class": "form-control"}),
        help_text="Price per level 4 scroll in gold pieces.",
    )
    price_5 = IntegerField(
        min_value=0,
        initial=3000,
        label="Level 5 (gp)",
        widget=forms.NumberInput(attrs={"class": "form-control"}),
        help_text="Price per level 5 scroll in gold pieces.",
    )
    price_6 = IntegerField(
        min_value=0,
        initial=20000,
        label="Level 6 (gp)",
        widget=forms.NumberInput(attrs={"class": "form-control"}),
        help_text="Price per level 6 scroll in gold pieces.",
    )
    price_7 = IntegerField(
        min_value=0,
        initial=25000,
        label="Level 7 (gp)",
        widget=forms.NumberInput(attrs={"class": "form-control"}),
        help_text="Price per level 7 scroll in gold pieces.",
    )
    price_8 = IntegerField(
        min_value=0,
        initial=30000,
        label="Level 8 (gp)",
        widget=forms.NumberInput(attrs={"class": "form-control"}),
        help_text="Price per level 8 scroll in gold pieces.",
    )
    price_9 = IntegerField(
        min_value=0,
        initial=100000,
        label="Level 9 (gp)",
        widget=forms.NumberInput(attrs={"class": "form-control"}),
        help_text="Price per level 9 scroll in gold pieces.",
    )

    def clean(self):
        """Validate the form."""
        cleaned_data = super().clean()
        levels = [int(level) for level in cleaned_data.get("levels", [])]
        prices = [
            cleaned_data.get("price_0"),
            cleaned_data.get("price_1"),
            cleaned_data.get("price_2"),
            cleaned_data.get("price_3"),
            cleaned_data.get("price_4"),
            cleaned_data.get("price_5"),
            cleaned_data.get("price_6"),
            cleaned_data.get("price_7"),
            cleaned_data.get("price_8"),
            cleaned_data.get("price_9"),
        ]
        # Ensure all levels have prices
        for level, price in zip(levels, prices):
            if price is None:
                raise forms.ValidationError(f"Price for level {level} is required.")
        return cleaned_data

    def get_prices_cp(self) -> List[int]:
        """Convert prices from gp to copper pieces (gp * 100)."""
        prices = [
            self.cleaned_data.get("price_0"),
            self.cleaned_data.get("price_1"),
            self.cleaned_data.get("price_2"),
            self.cleaned_data.get("price_3"),
            self.cleaned_data.get("price_4"),
            self.cleaned_data.get("price_5"),
            self.cleaned_data.get("price_6"),
            self.cleaned_data.get("price_7"),
            self.cleaned_data.get("price_8"),
            self.cleaned_data.get("price_9"),
        ]
        return [int(price) * 100 for price in prices if price is not None]
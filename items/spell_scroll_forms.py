"""Form for the "Add spell scrolls" import page."""

from django import forms

from items.spell_scrolls import DEFAULT_PRICES_GP, LEVELS

MAX_PRICE_GP = 10_000_000


class SpellScrollImportForm(forms.Form):
    """Pick spell levels to import and edit the price per level.

    Levels 0-3 (cantrips through level 3) are preselected. Prices are in
    gold pieces and default to the SRD scroll prices.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for level in LEVELS:
            self.fields[f"import_{level}"] = forms.BooleanField(
                required=False,
                initial=level <= 3,
                label="Cantrip" if level == 0 else f"Level {level}",
            )
            self.fields[f"price_{level}"] = forms.IntegerField(
                required=False,
                initial=DEFAULT_PRICES_GP[level],
                min_value=0,
                max_value=MAX_PRICE_GP,
                label="Price (gp)",
                widget=forms.NumberInput(attrs={"class": "form-control", "min": "0"}),
            )

    def clean(self):
        cleaned = super().clean()
        selected = [level for level in LEVELS if cleaned.get(f"import_{level}")]
        if not selected:
            raise forms.ValidationError("Select at least one spell level to import.")
        # For selected levels, ensure price is provided and valid
        for level in selected:
            price = cleaned.get(f"price_{level}")
            if price is None:
                # Use default if blank
                cleaned[f"price_{level}"] = DEFAULT_PRICES_GP[level]
            elif not isinstance(price, int) or price < 0 or price > MAX_PRICE_GP:
                self.add_error(f"price_{level}", f"Price must be between 0 and {MAX_PRICE_GP} gp.")
        return cleaned

    def selected_levels(self):
        """Levels ticked on the form."""
        return [level for level in LEVELS if self.cleaned_data.get(f"import_{level}")]

    def prices_cp(self):
        """Price per selected level in copper pieces."""
        prices = {}
        for level in LEVELS:
            if self.cleaned_data.get(f"import_{level}"):
                gp = self.cleaned_data.get(f"price_{level}") or DEFAULT_PRICES_GP[level]
                prices[level] = gp * 100
        return prices

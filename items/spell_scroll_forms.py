"""Form for the "Add spell scrolls" import page."""

from django import forms

from items.spell_scrolls import DEFAULT_PRICES_GP, LEVELS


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
                label="Price (gp)",
                widget=forms.NumberInput(attrs={"class": "form-control", "min": "0"}),
            )

    def selected_levels(self):
        """Levels ticked on the form."""
        return [level for level in LEVELS if self.cleaned_data.get(f"import_{level}")]

    def prices_cp(self):
        """Price per selected level in copper pieces.

        A blank price falls back to the SRD default for that level.
        """
        prices = {}
        for level in LEVELS:
            if self.cleaned_data.get(f"import_{level}"):
                gp = self.cleaned_data.get(f"price_{level}") or DEFAULT_PRICES_GP[level]
                prices[level] = gp * 100
        return prices

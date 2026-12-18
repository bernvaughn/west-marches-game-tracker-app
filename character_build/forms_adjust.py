"""Form for the adjustment line of one sheet number."""

from django import forms

from character_options import rules
from character_options.effects import ADJUSTMENT_MAX


class AdjustNumberForm(forms.Form):
    """An amount other than 0 and a note."""

    amount = forms.IntegerField(
        min_value=-ADJUSTMENT_MAX,
        max_value=ADJUSTMENT_MAX,
        widget=forms.NumberInput(attrs={"class": "form-control"}),
    )
    note = forms.CharField(
        max_length=rules.NOTE_MAX,
        strip=True,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )

    def clean_amount(self):
        amount = self.cleaned_data["amount"]
        if amount == 0:
            raise forms.ValidationError("Enter a plus or a minus, not 0.")
        return amount

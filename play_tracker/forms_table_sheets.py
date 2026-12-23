from django import forms

from player_characters.forms_slips import SlipsForm


class TableSheetsForm(SlipsForm):
    """The characters to print table sheets for. Same queryset and messages as the slips picker."""

    double_sided = forms.BooleanField(required=False, label="Double-sided")

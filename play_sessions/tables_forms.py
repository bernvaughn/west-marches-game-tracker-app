"""Forms for session tables."""

from django import forms


class AddTableForm(forms.Form):
    name = forms.CharField(
        max_length=100,
        required=False,
        strip=True,
        label="Table name (optional)",
        help_text='Leave blank to show your name, for example "Sam\'s table".',
    )

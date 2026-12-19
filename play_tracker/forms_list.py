"""Forms for the play copy list."""

from django import forms

from .models import NAME_MAX


class RenameForm(forms.Form):
    """A blank name returns the copy to its default display name."""

    name = forms.CharField(max_length=NAME_MAX, required=False, strip=True)

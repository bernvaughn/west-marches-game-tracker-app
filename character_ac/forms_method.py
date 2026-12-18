"""The form that switches the AC method."""

from django import forms

from .models import CharacterAc


class MethodForm(forms.Form):
    to = forms.ChoiceField(choices=CharacterAc.Method.choices, widget=forms.HiddenInput)

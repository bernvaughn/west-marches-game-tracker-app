from django import forms

from ..models import Plan


class AccountPlanForm(forms.Form):
    plan = forms.ChoiceField(choices=Plan.choices)
    q = forms.CharField(required=False, max_length=200)

"""The form that picks the AC role of an item."""

from django import forms

from items import armor

_LABELS = {"armor": "Armor", "shield": "Shield", "bonus": "AC bonus (stacks)"}


class WornForm(forms.Form):
    role = forms.ChoiceField(widget=forms.RadioSelect)

    def __init__(self, *args, item, mark=None, **kwargs):
        super().__init__(*args, **kwargs)
        roles = armor.roles_for(item)
        self.fields["role"].choices = [(r, _LABELS[r]) for r in roles]
        if mark is not None and mark.role in roles:
            initial = mark.role
        else:
            initial = "armor" if item.armor_base_ac is not None else "shield"
        self.fields["role"].initial = initial

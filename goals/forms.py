"""Forms for the goal manage pages: the goal, its coin and point needs, and item rows."""

from django import forms
from django.db.models import Q
from django.forms import BaseInlineFormSet, inlineformset_factory

from items.models import Item
from items.widgets import ItemPickerWidget
from ledger.coins import CoinsField
from shops.widgets import BuildingSelect
from shops.street_positions import first_free_street_position

from .models import ClubGoal, GoalItemNeed

NO_NEED_ERROR = "Set at least one need: coins, an item or downtime points."
DUPLICATE_ITEM_ERROR = "Each item can appear only once."
MAX_ITEM_ROWS = 10


class GoalForm(forms.ModelForm):
    coins_needed = CoinsField(required=False, label="Coins needed")
    points_needed = forms.IntegerField(min_value=0, required=False, label="Downtime points needed")
    street_position = forms.IntegerField(
        min_value=0,
        required=False,
        label="Street position",
        help_text="Leave blank to use the first free lot on the Town street.",
        widget=forms.NumberInput(attrs={'value': ''})
    )

    class Meta:
        model = ClubGoal
        fields = [
            "name",
            "description",
            "building",
            "street_position",
            "coins_needed",
            "points_needed",
        ]
        widgets = {"building": BuildingSelect}

    def __init__(self, *args, club, locked=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.club = club
        self.locked = locked
        print(f"DEBUG: instance.pk = {getattr(self.instance, 'pk', 'NO PK ATTR')}, type = {type(self.instance)}")
        if locked:
            self.fields["coins_needed"].disabled = True
            self.fields["points_needed"].disabled = True
        if not self.instance.pk:
            self.initial.pop("street_position", None)
            self.fields["street_position"].value = None

    def clean_street_position(self):
        value = self.cleaned_data.get("street_position")
        if value is None:
            # For unsaved instances, use first_free_street_position
            if not self.instance.pk:
                return first_free_street_position(self.club)
            return self.instance.street_position
        return value

    def clean_points_needed(self):
        return self.cleaned_data.get("points_needed") or 0

    def clean_coins_needed(self):
        return self.cleaned_data.get("coins_needed") or 0


class ItemNeedForm(forms.ModelForm):
    quantity = forms.IntegerField(min_value=1)

    class Meta:
        model = GoalItemNeed
        fields = ["item", "quantity"]

    def __init__(self, *args, club, **kwargs):
        super().__init__(*args, **kwargs)
        current = self.instance.item_id if self.instance.pk else None
        self.fields["item"].queryset = Item.objects.for_club(club).filter(
            Q(retired=False) | Q(pk=current)
        )
        self.fields["item"].widget = ItemPickerWidget(
            club=club, attrs={"placeholder": "Search items..."}
        )


def live_forms(formset):
    return [
        f
        for f in formset.forms
        if getattr(f, "cleaned_data", None) and not f.cleaned_data.get("DELETE")
    ]


class BaseItemNeedFormSet(BaseInlineFormSet):
    def clean(self):
        # Check first: the model formset's own unique check words it differently.
        items = [f.cleaned_data["item"] for f in live_forms(self) if f.cleaned_data.get("item")]
        if len(items) != len(set(items)):
            raise forms.ValidationError(DUPLICATE_ITEM_ERROR)
        super().clean()


ItemNeedFormSet = inlineformset_factory(
    ClubGoal,
    GoalItemNeed,
    form=ItemNeedForm,
    formset=BaseItemNeedFormSet,
    extra=MAX_ITEM_ROWS,
    max_num=MAX_ITEM_ROWS,
    absolute_max=MAX_ITEM_ROWS,
    validate_max=True,
    can_delete=True,
    can_delete_extra=False,
)


def check_needs(form, formset):
    """Add a form error when coins, points and item rows are all zero or empty.

    Call it after both are valid. `formset` is None when the needs are locked.
    """
    if formset is None:
        return
    cleaned = form.cleaned_data
    if cleaned.get("coins_needed") or cleaned.get("points_needed") or live_forms(formset):
        return
    form.add_error(None, NO_NEED_ERROR)

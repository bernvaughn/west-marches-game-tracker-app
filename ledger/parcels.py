from django import forms
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.forms import BaseInlineFormSet, ModelForm, inlineformset_factory

from accounts.scoping import club_get_object_or_404
from items.models import Item
from items.widgets import ItemPickerWidget

from .coins import CoinsField
from .models import LootParcel, LootParcelLine

MAX_LINES = 20
DUPLICATE_NAME = "A parcel with this name already exists."
DUPLICATE_ITEM = "Each item can appear only once."
NOT_EMPTY = "Add coins or at least one item."


class ParcelForm(ModelForm):
    coins = CoinsField(required=False, label="Coins per character")

    class Meta:
        model = LootParcel
        fields = ["name", "coins"]

    def __init__(self, *args, club=None, **kwargs):
        self.club = club
        super().__init__(*args, **kwargs)

    def clean_name(self):
        name = (self.cleaned_data.get("name") or "").strip()
        if name and self.club is not None:
            qs = LootParcel.objects.for_club(self.club).filter(name__iexact=name)
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise ValidationError(DUPLICATE_NAME)
        return name

    def clean_coins(self):
        return self.cleaned_data.get("coins") or 0


class ParcelLineForm(ModelForm):
    quantity = forms.IntegerField(min_value=1)

    class Meta:
        model = LootParcelLine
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


class BaseParcelLineFormSet(BaseInlineFormSet):
    def clean(self):
        items = [f.cleaned_data["item"] for f in live_forms(self) if f.cleaned_data.get("item")]
        if len(items) != len(set(items)):
            raise ValidationError(DUPLICATE_ITEM)
        super().clean()


def check_not_empty(form, formset):
    """Add a form error when coins are 0 and no item line is live."""
    if not form.cleaned_data.get("coins") and not live_forms(formset):
        form.add_error(None, NOT_EMPTY)


def parcels_for(club):
    """Return all loot parcels for a club, ordered by name and ID."""
    return LootParcel.objects.for_club(club).order_by("name", "id")


def parcel_prefill(parcel):
    """Return coins and lines for a parcel, skipping retired items."""
    lines = []
    for line in parcel.lines.select_related("item"):
        if line.item.retired:
            continue
        lines.append((line.item, line.quantity))
    return {"coins": parcel.coins, "lines": lines}


def parcel_from_query(request):
    """Return the club's parcel named by ?parcel=, None when absent, 404 when not the club's."""
    parcel_id = request.GET.get("parcel", "")
    if not parcel_id.isdigit():
        return None
    return club_get_object_or_404(request, LootParcel, pk=int(parcel_id))


ParcelLineFormSet = inlineformset_factory(
    LootParcel,
    LootParcelLine,
    form=ParcelLineForm,
    formset=BaseParcelLineFormSet,
    fields=["item", "quantity"],
    extra=MAX_LINES,
    max_num=MAX_LINES,
    absolute_max=MAX_LINES,
    validate_max=True,
    can_delete=True,
    can_delete_extra=False,
)

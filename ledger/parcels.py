from django import forms
from django.core.exceptions import ValidationError
from django.forms import ModelForm, inlineformset_factory

from .models import LootParcel, LootParcelLine

MAX_LINES = 20


class CoinsField(forms.IntegerField):
    """Field for entering coins per character."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("required", False)
        super().__init__(*args, **kwargs)

    def clean(self, value):
        value = super().clean(value)
        return value or 0


class ParcelForm(ModelForm):
    coins = CoinsField(label="Coins per character")

    class Meta:
        model = LootParcel
        fields = ["name", "coins"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
        }

    def __init__(self, *args, club=None, **kwargs):
        self.club = club
        super().__init__(*args, **kwargs)

    def clean_name(self):
        name = self.cleaned_data.get("name")
        if name:
            name = name.strip()
            if not name:
                raise ValidationError("Parcel name cannot be empty.")
            if self.club is not None:
                qs = LootParcel.objects.filter(club=self.club, name=name)
                if self.instance.pk:
                    qs = qs.exclude(pk=self.instance.pk)
                if qs.exists():
                    raise ValidationError("A parcel with this name already exists in this club.")
        return name

    def clean(self):
        cleaned_data = super().clean()
        coins = cleaned_data.get("coins", 0)
        if coins < 0:
            raise ValidationError("Coins cannot be negative.")
        return cleaned_data


class ParcelLineForm(ModelForm):
    class Meta:
        model = LootParcelLine
        fields = ["item", "quantity"]
        widgets = {
            "quantity": forms.NumberInput(attrs={"class": "form-control", "min": 1}),
        }

    def clean_item(self):
        item = self.cleaned_data.get("item")
        if item and item.retired:
            raise ValidationError("This item is retired and cannot be added.")
        return item

    def clean_quantity(self):
        quantity = self.cleaned_data.get("quantity")
        if quantity < 1:
            raise ValidationError("Quantity must be at least 1.")
        return quantity


class BaseParcelLineFormSet(forms.BaseInlineFormSet):
    def total_form_count(self):
        count = super().total_form_count()
        if self.initial_form_count() > count:
            return self.initial_form_count()
        return count

    def clean(self):
        """Check for duplicate items and cross-club items in the formset."""
        super().clean()
        club = getattr(self, "club", None) or getattr(self.instance, "club", None)
        items = []
        for form in self.forms:
            if not form.cleaned_data or form.cleaned_data.get("DELETE"):
                continue
            item = form.cleaned_data.get("item")
            if item:
                items.append(item)
                if club is not None and item.club_id != club.id:
                    raise ValidationError(f"Item '{item.name}' is not available for this club.")
        if len(items) != len(set(items)):
            raise ValidationError("Each item can appear only once.")


def check_not_empty(form, formset):
    """Check that either coins are provided or at least one live line exists."""
    if form.is_bound and form.cleaned_data.get("coins", 0) == 0:
        live_forms = [
            f for f in formset.forms if f.cleaned_data and not f.cleaned_data.get("DELETE", False)
        ]
        if not live_forms:
            raise ValidationError("Add coins or at least one item.")


def parcels_for(club):
    """Return all loot parcels for a club, ordered by name and ID."""
    return LootParcel.objects.filter(club=club).order_by("name", "id").select_related("created_by")


def parcel_prefill(parcel):
    """Return coins and lines for a parcel, skipping retired items."""
    lines = []
    for line in parcel.lines.select_related("item"):
        if line.item.retired:
            continue
        lines.append((line.item, line.quantity))
    return {"coins": parcel.coins, "lines": lines}


def parcel_from_query(request):
    """Get the parcel from the query parameters."""
    parcel_id = request.GET.get("parcel")
    if not parcel_id or not parcel_id.isdigit():
        return None
    try:
        parcel_id = int(parcel_id)
        from accounts.scoping import club_get_object_or_404

        return club_get_object_or_404(request, LootParcel, pk=parcel_id)
    except ValueError:
        raise forms.ValidationError("Invalid parcel ID.") from None


ParcelLineFormSet = inlineformset_factory(
    LootParcel,
    LootParcelLine,
    form=ParcelLineForm,
    formset=BaseParcelLineFormSet,
    fields=["item", "quantity"],
    extra=MAX_LINES,
    max_num=MAX_LINES,
    absolute_max=MAX_LINES,
    can_delete=True,
)
ParcelLineFormSet.prefix = "line"

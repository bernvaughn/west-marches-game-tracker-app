from django import forms
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db.models import Q

from accounts.models import Club
from items.models import Item, ItemTag
from items.widgets import ItemPickerWidget
from shops.buildings import Building
from shops.departments import MAX_DEPARTMENTS, validate_department_tags
from shops.models import Shop, ShopBuyEntry, ShopBuyTagEntry, ShopStock
from shops.widgets import BuildingSelect

PERCENT = [MinValueValidator(0), MaxValueValidator(1000)]


class SilhouetteSelect(forms.RadioSelect):
    """Radio buttons, each with a small preview of the silhouette."""

    template_name = "shops/widgets/radios.html"
    option_template_name = "shops/widgets/silhouette_option.html"


class DepartmentsWidget(forms.Widget):
    """Renders one <select name="departments"> per slot.

    Each slot is a department position. The order of slots is the priority order.
    Works without JavaScript: admin picks a tag in each blank slot, or "— none —" to clear.
    JavaScript adds move up/down, remove, and add-slot buttons.
    """

    template_name = "shops/widgets/departments.html"

    def __init__(self, choices=(), attrs=None):
        super().__init__(attrs)
        self.choices = list(choices)

    def get_context(self, name, value, attrs):
        context = super().get_context(name, value, attrs)
        # value is a list of tag IDs (strings or ints) in priority order
        selected_ids = [str(v) for v in (value or [])]
        # Build slots: existing selections + 2 blank slots, up to MAX_DEPARTMENTS total
        slots = []
        for idx, tag_id in enumerate(selected_ids):
            slots.append({"index": idx, "value": tag_id, "is_blank": False})
        blanks_to_add = max(2, MAX_DEPARTMENTS - len(selected_ids))
        for _i in range(blanks_to_add):
            if len(slots) >= MAX_DEPARTMENTS:
                break
            slots.append({"index": len(slots), "value": "", "is_blank": True})
        context["widget"]["slots"] = slots
        context["widget"]["choices"] = self.choices
        context["widget"]["max_departments"] = MAX_DEPARTMENTS
        return context

    def value_from_datadict(self, data, files, name):
        # Get all values for this name, keep order, drop blanks
        # Handle both MultiValueDict (has getlist) and plain dict
        if hasattr(data, "getlist"):
            values = data.getlist(name)
        else:
            values = data.get(name, [])
            if not isinstance(values, list):
                values = [values]
        return [v for v in values if v != ""]


class DepartmentsField(forms.Field):
    """An ordered list of the club's item tags.

    Clean turns the submitted IDs into ItemTag rows and validates them
    with validate_department_tags (other-club, repeat, max 12).
    Keeps the submitted order.
    """

    def __init__(self, club, **kwargs):
        kwargs.setdefault("required", False)
        kwargs.setdefault("label", "Departments")
        kwargs.setdefault(
            "help_text",
            "Items go in the first department whose tag they have. "
            "Everything else goes in General, shown last. Up to 12 tags.",
        )
        super().__init__(**kwargs)
        self.club = club
        # Choices are set by the form's __init__
        self.widget = DepartmentsWidget()

    def clean(self, value):
        # value is a list of tag ID strings from the widget
        if not value:
            return []
        # Turn IDs into ItemTag rows (not club-scoped on purpose)
        try:
            tag_ids = [int(v) for v in value]
        except (TypeError, ValueError):
            raise ValidationError("Pick a tag from the list.") from None
        tags = list(ItemTag.objects.filter(pk__in=tag_ids))
        # Preserve submitted order
        tag_map = {tag.pk: tag for tag in tags}
        ordered_tags = []
        for tag_id in tag_ids:
            tag = tag_map.get(tag_id)
            if tag is None:
                raise ValidationError("Pick a tag from the list.")
            ordered_tags.append(tag)
        # Validate: other-club, repeat, max 12
        try:
            validate_department_tags(self.club, ordered_tags)
        except ValidationError as e:
            # Re-raise as field errors
            raise ValidationError(e.messages) from None
        return ordered_tags


class ShopForm(forms.ModelForm):
    class Meta:
        model = Shop
        fields = [
            "name", "description", "keeper_name", "keeper_description",
            "color", "silhouette", "building", "street_position", "symbol",
            "sell_percent", "buy_percent", "buy_mode",
        ]  # fmt: skip
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "keeper_description": forms.Textarea(attrs={"rows": 3}),
            "silhouette": SilhouetteSelect,
            "building": BuildingSelect,
        }

    def __init__(self, *args, club=None, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("sell_percent", "buy_percent"):
            self.fields[name].validators.extend(PERCENT)
        # Left out of a post, these keep their model defaults.
        self.fields["building"].required = False
        self.fields["street_position"].required = False
        self.fields["buy_mode"].required = False
        self.fields["buy_mode"].help_text = (
            "Everything buys any item. Whitelist only buys only items on the buy list. "
            "Stocked only buys only items this shop sells. Changing the mode keeps the buy list."
        )

        # Determine club: from argument or instance
        form_club = club or (self.instance.club if self.instance.pk else None)
        if form_club is None:
            raise ValueError(
                "ShopForm requires a club (pass club= or use an instance with a club)."
            )

        # Departments field: ordered list of the club's item tags
        tag_choices = []
        # Non-retired tags from this club
        for tag in ItemTag.objects.for_club(form_club).filter(retired=False):
            tag_choices.append((tag.pk, tag.name))
        # Retired tags already in this shop's departments
        if self.instance.pk:
            for dept in self.instance.ordered_departments():
                if dept.tag.retired and dept.tag_id not in [c[0] for c in tag_choices]:
                    tag_choices.append((dept.tag.pk, f"{dept.tag.name} (retired)"))

        self.fields["departments"] = DepartmentsField(form_club)
        self.fields["departments"].widget.choices = tag_choices

        # Initial value for edit: tag IDs from shop.ordered_departments()
        if self.instance.pk:
            self.initial["departments"] = [
                str(d.tag_id) for d in self.instance.ordered_departments()
            ]
        else:
            self.initial["departments"] = []

    def clean_building(self):
        return self.cleaned_data.get("building") or Shop.Building.GENERAL_STORE

    def clean_buy_mode(self):
        # A post without the field keeps the saved mode (Everything for a new shop).
        return self.cleaned_data.get("buy_mode") or self.instance.buy_mode

    def clean_street_position(self):
        value = self.cleaned_data.get("street_position")
        return 0 if value is None else value

    def save_departments(self, shop):
        """Save the departments field by calling set_departments."""
        from shops.departments import set_departments

        departments = self.cleaned_data.get("departments")
        if departments is not None:
            set_departments(shop, departments)


class FixtureBuildingForm(forms.Form):
    """Form to change a TownFixture's building (cartographer/graveyard)."""

    building = forms.ChoiceField(choices=Building.choices, widget=BuildingSelect)

    def __init__(self, *args, fixture=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["building"].initial = fixture.building if fixture else Building.GENERAL_STORE
        self.fixture = fixture


class _StockPercentMixin:
    def _setup_percent(self):
        self.fields["quantity"].help_text = "Leave blank for unlimited."
        for name in ("sell_percent", "buy_percent"):
            self.fields[name].validators.extend(PERCENT)
            self.fields[name].help_text = "Leave blank to use the shop default."


class _StockBundleMixin:
    """Shared bundle_units field and validation for add/edit forms."""

    def _setup_bundle(self, shop):
        self.fields[
            "bundle_units"
        ].help_text = (
            "Units in one bundle. Use 1 for normal items. Price override applies per bundle."
        )
        self.fields["bundle_units"].validators.extend([MinValueValidator(1)])
        # Model has default=1, so field is not required in POST
        self.fields["bundle_units"].required = False

    def clean_bundle_units(self):
        bundle_units = self.cleaned_data.get("bundle_units")
        if bundle_units is None:
            bundle_units = 1
        item = self.cleaned_data.get("item") or getattr(self.instance, "item", None)
        if item and not item.is_stacked and bundle_units != 1:
            raise forms.ValidationError("Non-stacked items must have bundle size 1.")
        return bundle_units

    def clean(self):
        cleaned = super().clean()
        item = cleaned.get("item") or getattr(self.instance, "item", None)
        bundle_units = cleaned.get("bundle_units")
        shop = getattr(self, "shop", getattr(self.instance, "shop", None))
        if item and bundle_units and shop:
            qs = ShopStock.objects.filter(shop=shop, item=item, bundle_units=bundle_units)
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise forms.ValidationError(
                    f"This shop already has a bundle of {bundle_units} for this item."
                )
        return cleaned


class StockAddForm(_StockBundleMixin, _StockPercentMixin, forms.ModelForm):
    class Meta:
        model = ShopStock
        fields = ["item", "bundle_units", "quantity", "sell_percent", "buy_percent"]

    def __init__(self, *args, shop, **kwargs):
        super().__init__(*args, **kwargs)
        self.shop = shop
        # Stacked items may get another line with a new bundle size.
        self.fields["item"].queryset = (
            Item.objects.for_club(shop.club)
            .filter(retired=False)
            .exclude(Q(is_stacked=False) & Q(stock_entries__shop=shop))
        )
        self.fields["item"].widget = ItemPickerWidget(
            club=shop.club, allow_enchanted=True
        )  # the generated item exists once picked, so the queryset accepts it.
        self._setup_percent()
        self._setup_bundle(shop)
        # Default bundle_units to 1
        self.fields["bundle_units"].initial = 1


BUY_PERCENT_HELP = "Leave blank to use the default: the stock line's buy %, else the shop's buy %."


class _BuyPercentMixin:
    def _setup_buy_percent(self):
        field = self.fields["buy_percent"]
        field.validators.extend(PERCENT)
        field.help_text = BUY_PERCENT_HELP


class ShopBuyEntryAddForm(_BuyPercentMixin, forms.ModelForm):
    class Meta:
        model = ShopBuyEntry
        fields = ["item", "buy_percent"]

    def __init__(self, *args, shop, **kwargs):
        super().__init__(*args, **kwargs)
        self.shop = shop
        self.fields["item"].queryset = Item.objects.for_club(shop.club).filter(retired=False)
        self.fields["item"].widget = ItemPickerWidget(club=shop.club, allow_enchanted=True)
        self._setup_buy_percent()

    def clean_item(self):
        item = self.cleaned_data["item"]
        if ShopBuyEntry.objects.filter(shop=self.shop, item=item).exists():
            raise forms.ValidationError("This item is already on the buy list.")
        return item


class ShopBuyTagEntryAddForm(_BuyPercentMixin, forms.ModelForm):
    class Meta:
        model = ShopBuyTagEntry
        fields = ["tag", "buy_percent"]

    def __init__(self, *args, shop, **kwargs):
        super().__init__(*args, **kwargs)
        self.shop = shop
        self.fields["tag"].queryset = ItemTag.objects.for_club(shop.club).filter(retired=False)
        self._setup_buy_percent()

    def clean_tag(self):
        tag = self.cleaned_data["tag"]
        if ShopBuyTagEntry.objects.filter(shop=self.shop, tag=tag).exists():
            raise forms.ValidationError("This tag is already on the buy list.")
        return tag


class ShopBuyEntryEditForm(_BuyPercentMixin, forms.ModelForm):
    class Meta:
        model = ShopBuyEntry
        fields = ["buy_percent"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._setup_buy_percent()


class StockEditForm(_StockBundleMixin, _StockPercentMixin, forms.ModelForm):
    class Meta:
        model = ShopStock
        fields = ["bundle_units", "quantity", "sell_percent", "buy_percent"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._setup_percent()
        self._setup_bundle(self.instance.shop)
        # Non-stacked items: bundle_units is forced to 1, disable the field
        if not self.instance.item.is_stacked:
            self.fields["bundle_units"].disabled = True
            self.fields["bundle_units"].help_text = "Non-stacked items always use bundle size 1."


class StreetSettingsForm(forms.ModelForm):
    class Meta:
        model = Club
        fields = ["street_min_gap", "street_max_gap", "street_stall_gap"]

    def clean(self):
        data = super().clean()
        low, high = data.get("street_min_gap"), data.get("street_max_gap")
        if low is not None and high is not None and high < low:
            self.add_error("street_max_gap", "The maximum can't be lower than the minimum.")
        return data

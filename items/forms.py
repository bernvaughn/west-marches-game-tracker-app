from django import forms
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.db.models.functions import Lower
from django.forms import BaseInlineFormSet, inlineformset_factory
from django.urls import reverse
from django.utils.html import format_html, format_html_join

from ledger.coins import CoinsField

from . import rarity
from .coin_range import validate_coin_range
from .magic_types import NONE_LABEL, MagicType
from .models import ContainerSlot, ContainerSlotOption, Item, ItemTag
from .services import can_toggle_stacked
from .widgets import ItemPickerWidget


class OptionalCoinsField(CoinsField):
    """CoinsField that returns None when all parts are blank.

    The base CoinsField.compress returns 0 for empty input, but for the coin
    range fields we need to distinguish "blank" (no range) from "0 cp" (min=0).
    """

    def compress(self, data_list):
        if not data_list or all(v in (None, "") for v in data_list):
            return None
        return super().compress(data_list)


class ItemForm(forms.ModelForm):
    value = CoinsField(required=False, label="Value")

    coins_min = OptionalCoinsField(
        required=False,
        label="Smallest coin amount",
        help_text="Blank means no range. Min may be 0.",
    )
    coins_max = OptionalCoinsField(
        required=False,
        label="Largest coin amount",
        help_text="Blank means no range. Max must be at least 1.",
    )
    coins_round = OptionalCoinsField(
        required=False,
        label="Round to",
        help_text="Blank means no rounding. Rolls only multiples of this step.",
    )

    is_stacked = forms.BooleanField(
        required=False,
        label="Stacked item",
        widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
        help_text="The item is sold in bundles but used one unit at a time "
        "(parchment by the sheet, rope by the foot).",
    )
    unit_name = forms.CharField(
        required=False,
        max_length=40,
        label="Unit name",
        widget=forms.TextInput(attrs={"class": "form-control"}),
        help_text="Name of one unit, e.g. sheet, ft or arrow.",
    )
    value_units = forms.IntegerField(
        required=False,
        min_value=1,
        initial=1,
        label="Units the value covers",
        widget=forms.NumberInput(attrs={"min": 1, "class": "form-control"}),
        help_text="How many units the value covers. 1 for a normal item.",
    )
    weight = forms.IntegerField(
        required=False,
        min_value=0,
        label="Weight (hundredths of lb)",
        widget=forms.NumberInput(attrs={"min": 0, "class": "form-control"}),
        help_text=(
            "Weight of the number of units in 'Weight units' (default 1). Leave blank if unknown."
        ),
    )
    weight_units = forms.IntegerField(
        required=False,
        min_value=1,
        initial=1,
        label="Weight units",
        widget=forms.NumberInput(attrs={"min": 1, "class": "form-control"}),
        help_text="How many units the weight covers. 1 for a normal item.",
    )
    no_starting_equipment = forms.BooleanField(
        required=False,
        label="Not allowed as starting equipment",
        widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
        help_text="Players cannot pick this item as a magic starting item.",
    )

    class Meta:
        model = Item
        fields = [
            "name",
            "symbol",
            "description",
            "traits",
            "details",
            "gm_details",
            "rarity",
            "magic_type",
            "tags",
            "value",
            "is_stacked",
            "unit_name",
            "value_units",
            "weight",
            "weight_units",
            "coins_min",
            "coins_max",
            "coins_round",
            "leaves_behind",
            "leaves_behind_qty",
        ]
        field_order = [
            "name",
            "symbol",
            "description",
            "traits",
            "details",
            "gm_details",
            "rarity",
            "magic_type",
            "tags",
            "value",
            "is_stacked",
            "unit_name",
            "value_units",
            "weight",
            "weight_units",
            "coins_min",
            "coins_max",
            "coins_round",
            "leaves_behind",
            "leaves_behind_qty",
        ]
        widgets = {
            "rarity": forms.Select(attrs={"data-rarity-select": ""}),
            "tags": forms.CheckboxSelectMultiple,
        }

    def __init__(self, *args, club, locked_rarity=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.club = club
        # Tags: the club's active tags, plus any retired tag already on the item
        # (so saving does not drop it silently). A foreign-club id is rejected
        # by the club-filtered queryset ("Select a valid choice").
        tag_qs = ItemTag.objects.for_club(club)
        if self.instance.pk:
            tag_qs = tag_qs.filter(Q(retired=False) | Q(pk__in=self.instance.tags.values("pk")))
        else:
            tag_qs = tag_qs.filter(retired=False)
        self.fields["tags"].queryset = tag_qs.order_by(Lower("name"))
        self.fields["tags"].label = "Tags"
        if self.fields["tags"].queryset.exists():
            self.fields["tags"].help_text = "Pick any tags that describe this item."
        else:
            self.fields["tags"].help_text = (
                "This club has no tags yet. A club admin can add them on the manage tags page."
            )
        self.fields["rarity"].choices = [("", "—"), *rarity.GROUPS]
        if locked_rarity:
            self.fields["rarity"].initial = locked_rarity
            self.fields["rarity"].disabled = True
            self.fields["rarity"].help_text = "Locked to the slot's rarity"
        self.fields["magic_type"].choices = [("", NONE_LABEL), *MagicType.choices]
        self.fields["magic_type"].label = "Magic item type"
        self.fields["value"].help_text = format_html(
            '{}<span class="wm-stacked-hint">This price covers the units entered in '
            '"Units the value covers" (1 for a normal item).</span>',
            format_html(
                '<span class="wm-rarity-hint" data-rarity-hint>Suggested value:{}'
                '<span data-rarity-item="special" class="wm-rarity-item">'
                "No suggested range.</span></span>",
                format_html_join(
                    "",
                    '<span data-rarity-item="{}" class="wm-rarity-item">{} {}{}</span>',
                    (
                        (key, name, text, f" — e.g. {ex}" if ex else "")
                        for key, name, text, ex in rarity.ranges()
                    ),
                ),
            ),
        )
        if self.instance.pk:
            self.initial["value"] = self.instance.value_cp
            self.initial["is_stacked"] = self.instance.is_stacked
            self.initial["unit_name"] = self.instance.unit_name
            self.initial["value_units"] = self.instance.value_units
            self.initial["weight"] = self.instance.weight_hundredth_lb
            self.initial["weight_units"] = self.instance.weight_units
            self.initial["coins_min"] = self.instance.coins_min_cp
            self.initial["coins_max"] = self.instance.coins_max_cp
            self.initial["coins_round"] = self.instance.coins_round_cp
            self.initial["no_starting_equipment"] = self.instance.no_starting_equipment
            # Add is_container field only on edit page (instance exists)
            self.fields["is_container"] = forms.BooleanField(
                required=False,
                label="Is container",
                initial=self.instance.is_container,
                widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
            )
        else:
            # On create form, remove the coin fields (they only exist on edit)
            self.fields.pop("coins_min", None)
            self.fields.pop("coins_max", None)
            self.fields.pop("coins_round", None)

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        clash = (
            Item.objects.for_club(self.club)
            .filter(name__iexact=name)
            .exclude(pk=self.instance.pk)
            .exists()
        )
        if clash:
            raise forms.ValidationError("An item with this name already exists in this club.")
        return name

    def clean(self):
        cleaned = super().clean()
        is_stacked = cleaned.get("is_stacked")
        is_container = cleaned.get("is_container", False)
        if is_stacked and is_container:
            raise forms.ValidationError("An item is a container or stacked, never both.")
        if is_stacked and not cleaned.get("unit_name"):
            self.add_error("unit_name", "A stacked item needs a unit name.")
        if (
            self.instance.pk
            and not can_toggle_stacked(self.instance)
            and "is_stacked" in self.changed_data
        ):
            convert_url = reverse("items:convert", args=[self.club.slug, self.instance.pk])
            self.add_error(
                "is_stacked",
                format_html(
                    'This item is owned or in use, so "stacked" cannot be toggled here. '
                    '<a href="{}">Convert to stacked&hellip;</a>',
                    convert_url,
                ),
            )
        # Validate coin range only for containers
        if is_container and not is_stacked:
            coins_min = cleaned.get("coins_min")
            coins_max = cleaned.get("coins_max")
            coins_round = cleaned.get("coins_round")
            # Skip if any coin field already has a field-level error
            if not (
                self.errors.get("coins_min")
                or self.errors.get("coins_max")
                or self.errors.get("coins_round")
            ):
                try:
                    validate_coin_range(coins_min, coins_max, coins_round)
                except ValidationError as e:
                    field_map = {
                        "coins_min_cp": "coins_min",
                        "coins_max_cp": "coins_max",
                        "coins_round_cp": "coins_round",
                    }
                    for key, messages in e.error_dict.items():
                        field_name = field_map.get(key)
                        if field_name:
                            for msg in messages:
                                self.add_error(field_name, msg)
        return cleaned

    def save(self, commit=True):
        self.instance.club = self.club
        self.instance.value_cp = self.cleaned_data.get("value") or 0
        if self.cleaned_data.get("is_stacked"):
            self.instance.is_stacked = True
            self.instance.unit_name = self.cleaned_data.get("unit_name") or ""
            self.instance.value_units = self.cleaned_data.get("value_units") or 1
            self.instance.weight_units = self.cleaned_data.get("weight_units") or 1
        else:
            self.instance.is_stacked = False
            self.instance.unit_name = ""
            self.instance.value_units = 1
            self.instance.weight_units = 1
        if "is_container" in self.cleaned_data:
            self.instance.is_container = self.cleaned_data["is_container"]
            is_container = self.cleaned_data["is_container"]
            if is_container:
                self.instance.coins_min_cp = self.cleaned_data.get("coins_min")
                self.instance.coins_max_cp = self.cleaned_data.get("coins_max")
                self.instance.coins_round_cp = self.cleaned_data.get("coins_round")
            else:
                # Container box unticked: clear the range
                self.instance.coins_min_cp = None
                self.instance.coins_max_cp = None
                self.instance.coins_round_cp = None
        weight = self.cleaned_data.get("weight")
        self.instance.weight_hundredth_lb = weight if weight is not None else None
        self.instance.no_starting_equipment = self.cleaned_data.get("no_starting_equipment", False)
        
        # Handle leaves_behind fields
        leaves_behind = self.cleaned_data.get("leaves_behind")
        leaves_behind_qty = self.cleaned_data.get("leaves_behind_qty", 1)
        if leaves_behind is not None:
            self.instance.leaves_behind = leaves_behind
            self.instance.leaves_behind_qty = leaves_behind_qty
        return super().save(commit=commit)
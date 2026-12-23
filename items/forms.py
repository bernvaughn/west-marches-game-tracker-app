import json
from decimal import ROUND_HALF_UP, Decimal

from django import forms
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.db.models.functions import Lower
from django.forms import BaseInlineFormSet, inlineformset_factory
from django.urls import reverse
from django.utils.html import format_html

from character_options.srd_edits import note_srd_edit
from ledger.coins import CoinsField

from . import armor, rarity, weapons
from .coin_range import validate_coin_range
from .enchanting import GeneratedItemLocked, ensure_hand_editable
from .leaves_behind import (
    MAX_LEAVES_BEHIND_QTY,
    validate_leaves_behind_qty,
    validate_leaves_behind_target,
)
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


def suggested_value_texts():
    """Value help line for every rarity key, keyed by rarity value ("" = none picked)."""
    texts = {"": "Pick a rarity to see a suggested value.", "special": "No suggested range."}
    for key, name, text, ex in rarity.ranges():
        texts[key] = f"Suggested value: {name} {text}" + (f" — e.g. {ex}" if ex else "")
    return texts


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
    weight = forms.DecimalField(
        required=False,
        min_value=0,
        max_digits=9,
        decimal_places=2,
        label="Weight (lb)",
        widget=forms.NumberInput(
            attrs={"min": 0, "step": "0.01", "inputmode": "decimal", "class": "form-control"}
        ),
        help_text=(
            "Weight of one item in lb, for example 1.25. For a stacked item, it is the weight "
            'of the "Weight units" under Advanced. Leave blank if unknown.'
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
    leaves_behind = forms.ModelChoiceField(
        queryset=Item.objects.none(),
        required=False,
        label="Leaves behind",
        widget=ItemPickerWidget(),
        help_text="Item left behind when this item is consumed, for example an empty vial.",
    )
    leaves_behind_qty = forms.IntegerField(
        required=False,
        min_value=1,
        max_value=MAX_LEAVES_BEHIND_QTY,
        initial=1,
        label="Leaves behind quantity",
        widget=forms.NumberInput(
            attrs={"min": 1, "max": MAX_LEAVES_BEHIND_QTY, "class": "form-control"}
        ),
        help_text="How many of the empty item each consumed unit leaves (1-99).",
    )

    weapon_properties = forms.MultipleChoiceField(
        required=False,
        choices=weapons.WEAPON_PROPERTIES,
        label="Properties",
        widget=forms.CheckboxSelectMultiple(attrs={"class": "wm-check-list--chips"}),
    )

    class Meta:
        model = Item
        fields = [
            "name",
            "symbol",
            "description",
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
            "armor_base_ac",
            "armor_dex",
            "ac_bonus",
            "weapon_category",
            "damage_dice",
            "damage_type",
            "versatile_dice",
            "weapon_properties",
            "range_normal_ft",
            "range_long_ft",
            "mastery",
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
            "armor_base_ac",
            "armor_dex",
            "ac_bonus",
            "weapon_category",
            "damage_dice",
            "damage_type",
            "versatile_dice",
            "weapon_properties",
            "range_normal_ft",
            "range_long_ft",
            "mastery",
            "coins_min",
            "coins_max",
            "coins_round",
            "leaves_behind",
            "leaves_behind_qty",
        ]
        help_texts = {
            "rarity": (
                "Everyday goods use Trivial to Exotic. Magic items use Common to Legendary, "
                "the same scale as enchantments."
            ),
        }
        widgets = {
            "rarity": forms.Select(attrs={"data-rarity-select": ""}),
            "tags": forms.CheckboxSelectMultiple(attrs={"class": "wm-check-list--chips"}),
            "armor_base_ac": forms.NumberInput(
                attrs={"min": armor.BASE_MIN, "max": armor.BASE_MAX, "class": "form-control"}
            ),
            "armor_dex": forms.Select(),
            "weapon_category": forms.Select(),
            "damage_dice": forms.TextInput(attrs={"class": "form-control"}),
            "damage_type": forms.Select(),
            "versatile_dice": forms.TextInput(attrs={"class": "form-control"}),
            "range_normal_ft": forms.NumberInput(attrs={"class": "form-control"}),
            "range_long_ft": forms.NumberInput(attrs={"class": "form-control"}),
            "mastery": forms.Select(),
            "ac_bonus": forms.NumberInput(
                attrs={
                    "min": armor.BONUS_MIN,
                    "max": armor.BONUS_MAX,
                    "step": 1,
                    "class": "form-control",
                }
            ),
        }
        labels = {
            "armor_base_ac": "Base AC",
            "armor_dex": "Dexterity rule",
            "ac_bonus": "AC bonus (shield, ring or magic armor)",
            "weapon_category": "Category",
            "damage_dice": "Damage dice",
            "damage_type": "Damage type",
            "versatile_dice": "Versatile damage dice",
            "range_normal_ft": "Normal range (ft)",
            "range_long_ft": "Long range (ft)",
            "mastery": "Mastery",
        }

    ADVANCED_FIELDS = (
        "is_stacked",
        "unit_name",
        "value_units",
        "weight_units",
        "leaves_behind",
        "leaves_behind_qty",
    )
    _ADVANCED_DEFAULTS = {"value_units": "1", "weight_units": "1", "leaves_behind_qty": "1"}

    ARMOR_FIELDS = ("armor_base_ac", "armor_dex", "ac_bonus")

    WEAPON_FIELDS = (
        "weapon_category",
        "damage_dice",
        "damage_type",
        "versatile_dice",
        "weapon_properties",
        "range_normal_ft",
        "range_long_ft",
        "mastery",
    )

    def basic_fields(self):
        hidden = self.ADVANCED_FIELDS + self.ARMOR_FIELDS + self.WEAPON_FIELDS
        return [f for f in self.visible_fields() if f.name not in hidden]

    def armor_fields(self):
        return [self[name] for name in self.ARMOR_FIELDS if name in self.fields]

    def armor_open(self):
        return any(bf.errors or bf.value() not in (None, "") for bf in self.armor_fields())

    def weapon_fields(self):
        return [self[name] for name in self.WEAPON_FIELDS if name in self.fields]

    def weapon_open(self):
        return any(bf.errors or bf.value() not in (None, "", []) for bf in self.weapon_fields())

    def clean_weapon_properties(self):
        picked = set(self.cleaned_data["weapon_properties"])
        return ",".join(key for key, _ in weapons.WEAPON_PROPERTIES if key in picked)

    def advanced_fields(self):
        return [self[name] for name in self.ADVANCED_FIELDS if name in self.fields]

    def advanced_open(self):
        for bf in self.advanced_fields():
            if bf.errors:
                return True
            value = bf.value()
            if value is False or value is None:
                continue
            if str(value) not in ("", self._ADVANCED_DEFAULTS.get(bf.name, "")):
                return True
        return False

    def __init__(self, *args, club, locked_rarity=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.club = club
        self.fields["armor_dex"].choices = [("", "Not armor"), *armor.DEX_RULES]
        self.fields["weapon_category"].choices = [("", "Not a weapon"), *weapons.WEAPON_CATEGORIES]
        self.fields["damage_type"].choices = [("", "—"), *weapons.DAMAGE_TYPES]
        self.fields["mastery"].choices = [("", "—"), *weapons.MASTERIES]
        if not self.is_bound:
            self.initial["weapon_properties"] = weapons.property_keys(self.instance)
        if self.instance.club_id is None:
            self.instance.club = club
        # Leaves-behind picker: active items of this club, never the item
        # itself, plus the current target so saving keeps it selected.
        self.fields["leaves_behind"].widget = ItemPickerWidget(club=club)
        target_qs = Item.objects.for_club(club).filter(retired=False)
        if self.instance.pk:
            target_qs = target_qs.exclude(pk=self.instance.pk)
            if self.instance.leaves_behind_id:
                target_qs = target_qs | Item.objects.filter(pk=self.instance.leaves_behind_id)
        self.fields["leaves_behind"].queryset = target_qs.order_by(Lower("name"))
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
            self.fields[
                "tags"
            ].help_text = (
                "This club has no tags yet. A club admin can add them on the manage tags page."
            )
        self.fields["rarity"].choices = [("", "—"), *rarity.GROUPS]
        if locked_rarity:
            self.fields["rarity"].initial = locked_rarity
            self.fields["rarity"].disabled = True
            self.fields["rarity"].help_text = "Locked to the slot's rarity"
        self.fields["magic_type"].choices = [("", NONE_LABEL), *MagicType.choices]
        self.fields["magic_type"].label = "Magic item type"
        texts = suggested_value_texts()
        key = self["rarity"].value() or ""
        if key not in texts:
            key = ""
        self.fields["value"].help_text = format_html(
            '<span class="wm-rarity-hint" data-rarity-hint data-rarity-texts="{}">{}</span>'
            '<br><span class="wm-stacked-hint">For a stacked item, this price covers the '
            '"Units the value covers" under Advanced.</span>',
            json.dumps(texts, ensure_ascii=False),
            texts[key],
        )
        if self.instance.pk:
            self.initial["value"] = self.instance.value_cp
            self.initial["is_stacked"] = self.instance.is_stacked
            self.initial["unit_name"] = self.instance.unit_name
            self.initial["value_units"] = self.instance.value_units
            h = self.instance.weight_hundredth_lb
            self.initial["weight"] = None if h is None else Decimal(h) / 100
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
        try:
            ensure_hand_editable(self.instance)
        except GeneratedItemLocked as exc:
            raise forms.ValidationError(str(exc)) from exc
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
        # Leaves-behind target: same club, not itself, not retired, no loops.
        target = cleaned.get("leaves_behind")
        if target is not None and "leaves_behind" not in self.errors:
            try:
                validate_leaves_behind_target(self.instance, target)
            except ValidationError as exc:
                self.add_error("leaves_behind", exc.messages)
        qty = cleaned.get("leaves_behind_qty")
        if qty is not None and "leaves_behind_qty" not in self.errors:
            try:
                cleaned["leaves_behind_qty"] = validate_leaves_behind_qty(qty)
            except ValidationError as exc:
                self.add_error("leaves_behind_qty", exc.messages)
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
        self.instance.weight_hundredth_lb = (
            None
            if weight is None
            else int((weight * 100).to_integral_value(rounding=ROUND_HALF_UP))
        )
        self.instance.no_starting_equipment = self.cleaned_data.get("no_starting_equipment", False)
        if not self.cleaned_data.get("leaves_behind"):
            # No empty item: reset the quantity to the default.
            self.instance.leaves_behind = None
            self.instance.leaves_behind_qty = 1
        note_srd_edit(self.instance)
        return super().save(commit=commit)


class ConvertToStackedForm(forms.Form):
    """Form for the units one existing item is worth (story U124)."""

    unit_name = forms.CharField(
        required=True,
        max_length=40,
        label="Unit name",
        widget=forms.TextInput(attrs={"class": "form-control"}),
        help_text="Name of one unit after conversion, e.g. sheet, ft or arrow.",
    )
    factor = forms.IntegerField(
        required=True,
        min_value=1,
        initial=1,
        label="Units one existing {item} is worth",
        widget=forms.NumberInput(attrs={"min": 1, "class": "form-control"}),
        help_text="Multiplying factor: one old item becomes this many units.",
    )

    def __init__(self, *args, item=None, **kwargs):
        super().__init__(*args, **kwargs)
        if item is not None:
            self.fields["factor"].label = f"Units one existing {item.name} is worth"


class SlotForm(forms.ModelForm):
    """Form for a single container slot."""

    class Meta:
        model = ContainerSlot
        fields = ["chance_pct", "unknown", "position"]
        widgets = {
            "chance_pct": forms.NumberInput(
                attrs={"min": 1, "max": 100, "class": "form-control form-control-sm"}
            ),
            "position": forms.NumberInput(
                attrs={"min": 0, "class": "form-control form-control-sm"}
            ),
            "unknown": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def __init__(self, *args, container=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.container = container
        self.fields["chance_pct"].label = "Chance %"
        self.fields["chance_pct"].help_text = "1-100"
        self.fields["unknown"].label = "Unknown"
        self.fields["position"].label = "Order"
        self.fields["position"].help_text = "Display order"

    def clean_chance_pct(self):
        chance = self.cleaned_data["chance_pct"]
        if not 1 <= chance <= 100:
            raise forms.ValidationError("Chance must be between 1 and 100.")
        return chance

    def clean_position(self):
        position = self.cleaned_data["position"]
        if position < 0:
            raise forms.ValidationError("Order must be 0 or greater.")
        return position


class SlotOptionForm(forms.ModelForm):
    """Form for a single slot option."""

    class Meta:
        model = ContainerSlotOption
        fields = ["item", "qty_min", "qty_max", "weight"]
        widgets = {
            "qty_min": forms.NumberInput(attrs={"min": 1, "class": "form-control form-control-sm"}),
            "qty_max": forms.NumberInput(attrs={"min": 1, "class": "form-control form-control-sm"}),
            "weight": forms.NumberInput(attrs={"min": 1, "class": "form-control form-control-sm"}),
        }

    def __init__(self, *args, club=None, container=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.club = club
        self.container = container
        if club is not None:
            self.fields["item"].queryset = (
                Item.objects.filter(club=club)
                .exclude(pk=container.pk if container else None)
                .order_by("name")
            )
            self.fields["item"].widget = ItemPickerWidget(club=club, allow_enchanted=True)
        self.fields["item"].label = "Item"
        self.fields["qty_min"].label = "Qty min"
        self.fields["qty_max"].label = "Qty max"
        self.fields["weight"].label = "Weight"
        self.fields["weight"].help_text = "Relative weight for weighted pick"

    def clean_item(self):
        item = self.cleaned_data["item"]
        # Reject retired items unless this row already holds it
        if item.retired and not (self.instance.pk and self.instance.item_id == item.pk):
            raise forms.ValidationError(f'Item "{item}" is retired and cannot be added.')
        # Foreign club items are excluded by queryset, but double-check
        if self.club and item.club_id != self.club.id:
            raise forms.ValidationError("Item must belong to the same club.")
        # Self-reference check (cycle of length 1)
        if self.container and item.pk == self.container.pk:
            raise forms.ValidationError("A container cannot contain itself.")
        return item

    def clean(self):
        cleaned = super().clean()
        qty_min = cleaned.get("qty_min")
        qty_max = cleaned.get("qty_max")
        if qty_min is not None and qty_max is not None and qty_max < qty_min:
            raise forms.ValidationError("Qty max must be >= qty min.")
        return cleaned


class _OwnedFormSetMixin:
    """Shared helpers for the nested container formsets."""

    def _should_delete_form(self, form):
        if not hasattr(form, "cleaned_data"):
            return False
        return super()._should_delete_form(form)

    def in_use(self, form):
        """True for a row that is kept: not deleted and not an untouched blank row."""
        if self._should_delete_form(form):
            return False
        return not (form.empty_permitted and not form.has_changed())

    def kept_forms(self):
        return [f for f in self.forms if self.in_use(f)]

    def check_owned_ids(self):
        """Reject a posted row id that belongs to another parent."""
        owner = self.instance.pk
        for form in self.forms:
            obj = getattr(form, "cleaned_data", {}).get("id")
            if obj is not None and (owner is None or getattr(obj, self.fk.attname) != owner):
                raise forms.ValidationError(self.foreign_id_message)


class BaseSlotFormSet(_OwnedFormSetMixin, BaseInlineFormSet):
    """Formset for container slots. Each slot form owns a nested options formset."""

    foreign_id_message = "A posted slot does not belong to this container."

    def __init__(self, *args, club=None, container=None, **kwargs):
        self.club = club
        self.container = container
        super().__init__(*args, **kwargs)

    def add_fields(self, form, index):
        super().add_fields(form, index)
        prefix = f"{self.prefix}-{index}-opts"
        # A slot added in the browser has no nested management form yet.
        data = self.data if self.is_bound and f"{prefix}-TOTAL_FORMS" in self.data else None
        form.options = OptionFormSet(
            data,
            instance=form.instance,
            prefix=prefix,
            club=self.club,
            container=self.container,
        )
        # A new slot that keeps its default values still counts when it has an option.
        if form.empty_permitted and form.options.is_bound:
            if any(f.has_changed() for f in form.options.forms):
                form.empty_permitted = False

    def clean(self):
        super().clean()
        self.check_owned_ids()
        for form in self.kept_forms():
            opts = form.options
            if not opts.is_bound:
                raise forms.ValidationError("Every slot must have at least one option.")
            if not opts.is_valid():
                continue
            if not opts.kept_forms():
                raise forms.ValidationError("Every slot must have at least one option.")

    def is_valid(self):
        valid = super().is_valid()
        return valid and all(f.options.is_valid() for f in self.kept_forms())


class BaseOptionFormSet(_OwnedFormSetMixin, BaseInlineFormSet):
    """Formset for slot options."""

    foreign_id_message = "A posted option does not belong to this slot."

    def __init__(self, *args, club=None, container=None, **kwargs):
        self.club = club
        self.container = container
        super().__init__(*args, **kwargs)

    def _construct_form(self, i, **kwargs):
        kwargs.update({"club": self.club, "container": self.container})
        return super()._construct_form(i, **kwargs)

    def clean(self):
        super().clean()
        self.check_owned_ids()


SlotFormSet = inlineformset_factory(
    Item,
    ContainerSlot,
    form=SlotForm,
    formset=BaseSlotFormSet,
    extra=0,
    can_delete=True,
    can_order=False,
)


OptionFormSet = inlineformset_factory(
    ContainerSlot,
    ContainerSlotOption,
    form=SlotOptionForm,
    formset=BaseOptionFormSet,
    extra=1,
    can_delete=True,
    can_order=False,
)


class RetireForm(forms.Form):
    """Retire an item, with an optional replacement that holders' copies swap to (U711)."""

    replace_with = forms.ModelChoiceField(
        label="Replace with",
        queryset=Item.objects.none(),
        required=False,
        help_text="Optional. Every copy becomes this item, one for one. Coins do not change.",
    )

    def __init__(self, *args, club, **kwargs):
        super().__init__(*args, **kwargs)
        field = self.fields["replace_with"]
        # Retired items and the item itself stay valid here, so check_replacement
        # gives its clear message for them. Another club's item is an invalid choice.
        field.queryset = Item.objects.for_club(club)
        field.widget = ItemPickerWidget(
            club=club, allow_enchanted=True, attrs={"placeholder": "Search items..."}
        )

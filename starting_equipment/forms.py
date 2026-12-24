"""Forms and formsets for starting equipment entry management.

Item fields are club-scoped so a club can only pick from its own catalogue.
"""

from django import forms
from django.forms import inlineformset_factory

from agent_access.mcp.limits import MAX_DESCRIPTION, MAX_NAME
from character_options.models import Background, CharacterClass
from items.magic_types import MagicType
from items.models import Item
from items.widgets import ItemPickerWidget
from ledger.coins import format_coins
from starting_equipment.models import (
    MagicEntitlement,
    StartingEquipmentBackgroundEntry,
    StartingEquipmentBackgroundLine,
    StartingEquipmentClassEntry,
    StartingEquipmentClassLine,
    StartingEquipmentLevelCoins,
    StartingEquipmentTemplate,
)


def _item_queryset(club):
    """Return the club's items ordered by name for entry item pickers."""
    return Item.objects.filter(club=club).order_by("name")


def _class_option_queryset(club):
    """Return the club's CharacterClass records for entry class pickers."""
    return CharacterClass.objects.for_club(club).order_by("sort_order", "name")


def _background_option_queryset(club):
    """Return the club's Background records for entry background pickers."""
    return Background.objects.for_club(club).order_by("sort_order", "name")


GOLD_LABELS = {"gold_option_cp": "Gold instead of the kit (cp)"}
GOLD_HELP = {"gold_option_cp": "Leave blank to offer only the kit."}


LINE_FIELDS = ["item", "quantity", "is_choice", "choice_group", "choice_option", "coins_cp"]


class ClubItemMixin:
    """Mixin that scopes a form's ``item`` field to the current club."""

    def __init__(self, *args, club=None, template=None, **kwargs):
        # ``template`` is accepted (and ignored) so the shared entry view can
        # pass the same form_kwargs to the entry form and its line formset.
        super().__init__(*args, **kwargs)
        if club is not None and "item" in self.fields:
            self.fields["item"].queryset = _item_queryset(club)
        if "coins_cp" in self.fields:
            # A blank line-coins value cleans to 0.
            self.fields["coins_cp"].required = False
            self.fields["coins_cp"].label = "Line coins (cp)"

    def clean_coins_cp(self):
        value = self.cleaned_data.get("coins_cp")
        return 0 if value is None else value

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("choice_option", "").strip() and not (
            cleaned.get("is_choice") and cleaned.get("choice_group", "").strip()
        ):
            self.add_error(
                "choice_option",
                "Set a choice group and tick Is choice before you set a choice option.",
            )
        return cleaned


class ClassEntryForm(forms.ModelForm):
    def __init__(self, *args, club=None, template=None, **kwargs):
        # ``template`` is accepted (and ignored) so the shared entry view can
        # pass it to every entry form; only background entries need it.
        super().__init__(*args, **kwargs)
        if club is not None:
            self.fields["class_option"].queryset = _class_option_queryset(club)

    class Meta:
        model = StartingEquipmentClassEntry
        fields = ["class_option", "min_level", "max_level", "coins_cp", "gold_option_cp"]
        labels = GOLD_LABELS
        help_texts = GOLD_HELP


class ClassLineForm(ClubItemMixin, forms.ModelForm):
    class Meta:
        model = StartingEquipmentClassLine
        fields = LINE_FIELDS

    def __init__(self, *args, club=None, **kwargs):
        super().__init__(*args, club=club, **kwargs)
        if club is not None:
            self.fields["item"].widget = ItemPickerWidget(
                club=club, allow_enchanted=True, enchanted_starting_only=True
            )


ClassLineFormSet = inlineformset_factory(
    StartingEquipmentClassEntry,
    StartingEquipmentClassLine,
    form=ClassLineForm,
    extra=3,
    can_delete=True,
)


class BackgroundEntryForm(forms.ModelForm):
    def __init__(self, *args, club=None, template=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.template = template
        if club is not None:
            self.fields["background_option"].queryset = _background_option_queryset(club)

    class Meta:
        model = StartingEquipmentBackgroundEntry
        fields = ["background_option", "coins_cp", "gold_option_cp"]
        labels = GOLD_LABELS
        help_texts = GOLD_HELP

    def clean(self):
        cleaned_data = super().clean()
        option = cleaned_data.get("background_option")
        if option is not None and self.template is not None:
            qs = StartingEquipmentBackgroundEntry.objects.filter(
                template=self.template, background_option=option
            )
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                self.add_error(
                    "background_option",
                    f"This template already has a background entry for '{option.name}'. "
                    "Backgrounds are unique per template.",
                )
        return cleaned_data


class BackgroundLineForm(ClubItemMixin, forms.ModelForm):
    class Meta:
        model = StartingEquipmentBackgroundLine
        fields = LINE_FIELDS

    def __init__(self, *args, club=None, **kwargs):
        super().__init__(*args, club=club, **kwargs)
        if club is not None:
            self.fields["item"].widget = ItemPickerWidget(
                club=club, allow_enchanted=True, enchanted_starting_only=True
            )


BackgroundLineFormSet = inlineformset_factory(
    StartingEquipmentBackgroundEntry,
    StartingEquipmentBackgroundLine,
    form=BackgroundLineForm,
    extra=3,
    can_delete=True,
)


class LevelCoinsForm(forms.ModelForm):
    coin_bag = forms.ModelChoiceField(
        queryset=Item.objects.none(),
        required=False,
        label="Coin bag",
        help_text="Optional coin bag for this level. Leave blank to grant flat coins only.",
    )

    def __init__(self, *args, club=None, template=None, **kwargs):
        # ``template`` is accepted (and ignored) so the shared entry view can
        # pass the same form_kwargs to every entry form.
        super().__init__(*args, **kwargs)
        # A bag-only row is valid: blank coins clean to 0.
        self.fields["coins_cp"].required = False
        if club is not None:
            # Limit choices to the club's non-retired coin bags. A retired bag
            # already on the row stays a valid choice when editing.
            qs = Item.objects.filter(
                club=club,
                is_container=True,
                coins_max_cp__isnull=False,
                retired=False,
            )
            if self.instance and self.instance.pk and self.instance.coin_bag_id:
                qs = qs | Item.objects.filter(pk=self.instance.coin_bag_id)
            self.fields["coin_bag"].queryset = qs
            self.fields["coin_bag"].widget = ItemPickerWidget(club=club)

    def clean_coins_cp(self):
        value = self.cleaned_data.get("coins_cp")
        if value is None:
            return 0
        return value

    class Meta:
        model = StartingEquipmentLevelCoins
        fields = ["level", "coins_cp", "coin_bag"]


class MagicEntitlementForm(forms.ModelForm):
    """Form for MagicEntitlement with band dropdown and rarity selection.

    Band maps to min_level/max_level. Rarity excludes legendary.
    Duplicate (template, band, rarity) is rejected in clean().
    """

    BAND_CHOICES = [
        (2, 4, "2–4"),
        (5, 10, "5–10"),
        (11, 16, "11–16"),
        (17, 20, "17–20"),
    ]

    band = forms.ChoiceField(
        label="Level band",
        choices=[],  # Populated in __init__
        help_text="Select the character level range this entitlement applies to.",
    )
    count = forms.IntegerField(
        min_value=1,
        label="Count",
        help_text="Number of items of this rarity for this level band.",
    )

    class Meta:
        model = MagicEntitlement
        fields = ["rarity", "count"]

    def __init__(self, *args, club=None, template=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.template = template

        # Build band choices from the standard bands
        band_choices = [(f"{min_l}-{max_l}", label) for min_l, max_l, label in self.BAND_CHOICES]

        # If editing an existing row with an off-table band, add it so edit still works
        if self.instance and self.instance.pk:
            existing_band = f"{self.instance.min_level}-{self.instance.max_level}"
            if existing_band not in [c[0] for c in band_choices]:
                band_choices.append((existing_band, f"{existing_band} (custom)"))

        self.fields["band"].choices = band_choices

        # Pre-select the band for existing instances
        if self.instance and self.instance.pk:
            self.initial["band"] = f"{self.instance.min_level}-{self.instance.max_level}"

        # Rarity: exclude legendary from the form
        from items.rarity import Rarity

        self.fields["rarity"].choices = [
            (Rarity.COMMON.value, Rarity.COMMON.label),
            (Rarity.UNCOMMON.value, Rarity.UNCOMMON.label),
            (Rarity.RARE.value, Rarity.RARE.label),
            (Rarity.VERY_RARE.value, Rarity.VERY_RARE.label),
        ]

        # If editing an existing legendary row, add it back as an option
        if self.instance and self.instance.pk and self.instance.rarity == Rarity.LEGENDARY.value:
            self.fields["rarity"].choices.append(
                (Rarity.LEGENDARY.value, f"{Rarity.LEGENDARY.label} (legacy)")
            )

    def clean(self):
        cleaned_data = super().clean()
        band = cleaned_data.get("band")
        rarity = cleaned_data.get("rarity")

        if band and rarity and self.template:
            # Parse band
            try:
                min_level, max_level = map(int, band.split("-"))
            except ValueError:
                self.add_error("band", "Invalid level band.")
                return cleaned_data

            # Check for duplicate (template, band, rarity) excluding this instance
            qs = MagicEntitlement.objects.filter(
                template=self.template,
                min_level=min_level,
                max_level=max_level,
                rarity=rarity,
            )
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                band_label = dict(self.fields["band"].choices).get(band, band)
                rarity_label = dict(self.fields["rarity"].choices).get(rarity, rarity)
                self.add_error(
                    "rarity",
                    f"This template already has {rarity_label} entries for levels {band_label}. "
                    "Edit that row instead.",
                )
        return cleaned_data

    def save(self, commit=True):
        instance = super().save(commit=False)
        # Set min_level and max_level from band
        band = self.cleaned_data.get("band")
        if band:
            instance.min_level, instance.max_level = map(int, band.split("-"))
        if commit:
            instance.save()
        return instance


def _option_label(option) -> str:
    """Build a radio label showing all items and coins of a choice option."""
    parts = ", ".join(f"{item.name} \u00d7{qty}" for item, qty in option.lines)
    if option.coins_cp:
        parts += f" ({format_coins(option.coins_cp)})"
    return parts


class StartingChoicesForm(forms.Form):
    """One required radio field per starting equipment choice group."""

    def __init__(self, groups, data=None, gold_sources=()):
        super().__init__(data=data)
        self._gold_sources = list(gold_sources)
        for source in self._gold_sources:
            self.fields[f"take_{source}"] = forms.ChoiceField(
                choices=[("kit", "Starting kit"), ("gold", "Gold only")],
                widget=forms.RadioSelect,
                initial="kit",
                required=True,
                error_messages={"required": "Pick the kit or the gold"},
            )
        self._group_keys = []
        for index, group in enumerate(groups):
            field_name = f"g_{index}"
            self._group_keys.append((field_name, group.key))
            self.fields[field_name] = forms.ChoiceField(
                label=group.label,
                choices=[(option.line_id, _option_label(option)) for option in group.options],
                widget=forms.RadioSelect,
                # With a gold option the pick only matters if the kit is taken (see clean).
                required=group.source not in self._gold_sources,
                error_messages={"required": "Pick one option"},
            )

    def clean(self):
        cleaned = super().clean()
        for source in ("class", "background"):
            if source not in self._gold_sources and self.data.get(f"take_{source}") == "gold":
                raise forms.ValidationError(
                    f"Gold is no longer offered for your {source}. "
                    "Check your choices and confirm again."
                )
        for name, key in self._group_keys:
            source = key.split(":")[0]
            if (
                source in self._gold_sources
                and cleaned.get(f"take_{source}") == "kit"
                and not cleaned.get(name)
            ):
                self.add_error(name, "Pick one option")
        return cleaned

    def take_gold(self):
        """Sources where the player chose gold, or an empty set if invalid."""
        if not self.is_bound or not self.is_valid():
            return frozenset()
        return frozenset(s for s in self._gold_sources if self.cleaned_data[f"take_{s}"] == "gold")

    def picks(self):
        """Return {group key: chosen line id} from cleaned data, or {} if invalid."""
        if not self.is_bound or not self.is_valid():
            return {}
        gold = self.take_gold()
        return {
            key: int(self.cleaned_data[name])
            for name, key in self._group_keys
            if key.split(":")[0] not in gold and self.cleaned_data.get(name)
        }


class TemplateForm(forms.ModelForm):
    """Form for creating and editing StartingEquipmentTemplate."""

    class Meta:
        model = StartingEquipmentTemplate
        fields = ["name", "description", "is_active"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, club, **kwargs):
        super().__init__(*args, **kwargs)
        self.club = club
        self.fields["name"].help_text = "Unique within this club."
        self.fields["description"].help_text = "Optional description of this template."
        self.fields[
            "is_active"
        ].help_text = (
            "Only one template can be active per club. Activating this will deactivate others."
        )

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        clash = (
            StartingEquipmentTemplate.objects.for_club(self.club)
            .filter(name__iexact=name)
            .exclude(pk=self.instance.pk)
            .exists()
        )
        if clash:
            raise forms.ValidationError("A template with this name already exists in this club.")
        return name

    def save(self, commit=True):
        self.instance.club = self.club
        return super().save(commit=commit)


class MagicItemRequestForm(forms.Form):
    """Form for requesting a new magic item for a slot.

    Name and description use the same limits as propose_item
    (MAX_NAME=200, MAX_DESCRIPTION=5000). The service still enforces
    the limits; the form provides user-facing validation messages.
    """

    name = forms.CharField(
        max_length=MAX_NAME,
        required=True,
        widget=forms.TextInput(attrs={"class": "form-control"}),
        label="Item name",
    )
    description = forms.CharField(
        max_length=MAX_DESCRIPTION,
        required=True,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 4}),
        label="Description",
    )
    magic_type = forms.ChoiceField(
        required=False,
        choices=[("", "Not sure"), *MagicType.choices],
        widget=forms.Select(attrs={"class": "form-select"}),
        label="Magic item type",
    )

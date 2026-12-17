"""Forms for editing one section of an adventure draft at a time."""

from typing import cast

from django import forms
from django.db.models import Q
from django.forms import formset_factory

from agent_access.mcp.limits import MAX_ENTRY_ITEMS, MAX_INT
from downtime.adventure.limits import GATE_MAX, GATE_MIN
from items.models import Item, ItemTag, normalize_tag_name, tag_named
from items.widgets import ItemPickerWidget
from ledger.coins import CoinsField
from player_characters.models import ABILITIES


class PromptForm(forms.Form):
    text = forms.CharField(
        label="Prompt text", required=False, widget=forms.Textarea(attrs={"rows": 3})
    )


class AvailableItemField(forms.ModelChoiceField):
    def label_from_instance(self, item):
        return f"{item} (retired)" if item.retired else str(item)


def available_items(club, current):
    return (
        Item.objects.filter(club=club)
        .filter(Q(retired=False) | Q(pk=current))
        .order_by("name", "pk")
    )


class ChoiceForm(forms.Form):
    label = forms.CharField(max_length=200)
    hint = forms.CharField(max_length=200, required=False)
    target = forms.ChoiceField(label="Goes to")
    gate_kind = forms.ChoiceField(
        label="Gate",
        choices=[("none", "None"), ("item_id", "Item"), ("tag", "Tag"), ("ability", "Ability")],
        help_text="Choose one gate and complete its matching fields.",
    )
    item_id = AvailableItemField(
        label="Required item", queryset=Item.objects.none(), required=False
    )
    tag = forms.ChoiceField(label="Required tag", required=False)
    ability = forms.ChoiceField(
        choices=[("", "---------"), *((name, label) for name, _, label in ABILITIES)],
        label="Required ability",
        required=False,
    )
    min = forms.IntegerField(
        label="Minimum ability score", min_value=GATE_MIN, max_value=GATE_MAX, required=False
    )

    def __init__(self, data, *, club, choice, may_add_prompt):
        choice = choice or {}
        gate = choice.get("gate") or {}
        target = choice.get("goes_to") or {}
        targets = [("outcome", "Outcome table")]
        if "prompt" in target:
            targets.append(("prompt", "Existing child prompt"))
            targets[0] = ("outcome", "New outcome table (replace child branch)")
        elif may_add_prompt:
            targets.append(
                ("prompt", "New child prompt (replace outcome)" if target else "New child prompt")
            )
        super().__init__(
            data,
            auto_id="choice_%s",
            initial={
                **choice,
                **gate,
                "gate_kind": next(
                    (kind for kind in ("item_id", "tag", "ability") if kind in gate), "none"
                ),
                "target": "prompt" if "prompt" in target else "outcome",
            },
        )
        cast(forms.ChoiceField, self.fields["target"]).choices = targets
        cast(AvailableItemField, self.fields["item_id"]).queryset = available_items(
            club, gate.get("item_id")
        )
        self.fields["item_id"].widget = ItemPickerWidget(
            club=club, attrs={"placeholder": "Search items..."}
        )

        gate_tag = gate.get("tag")
        match = (
            Q(pk__in=tag_named(ItemTag.objects.filter(club=club), gate_tag).values("pk"))
            if gate_tag
            else Q(pk__in=[])
        )
        tags = ItemTag.objects.filter(club=club).filter(Q(retired=False) | match)
        if gate_tag:
            stored = next(
                (
                    t.name
                    for t in tags
                    if normalize_tag_name(t.name) == normalize_tag_name(gate_tag)
                ),
                None,
            )
            if stored:
                self.initial["tag"] = stored
        cast(forms.ChoiceField, self.fields["tag"]).choices = [("", "---------")] + [
            (tag.name, f"{tag.name} (retired)" if tag.retired else tag.name)
            for tag in tags.order_by("name")
        ]

    def clean(self):
        data = self.cleaned_data
        kind = data.get("gate_kind", "")
        required = {"item_id": ("item_id",), "tag": ("tag",), "ability": ("ability", "min")}
        for field in required.get(kind, ()):
            if field in data and not data[field]:
                self.add_error(field, "This field is required for the selected gate.")
        return data

    def choice_fields(self):
        data = self.cleaned_data
        gate = {
            "none": None,
            "item_id": {"item_id": data["item_id"].pk} if data["item_id"] else None,
            "tag": {"tag": data["tag"]},
            "ability": {"ability": data["ability"], "min": data["min"]},
        }[data["gate_kind"]]
        return {"label": data["label"], "hint": data["hint"], "gate": gate}


class RewardForm(forms.Form):
    label = forms.CharField(label="Reward label", max_length=200)
    weight = forms.IntegerField(min_value=1, max_value=MAX_INT, initial=1)
    coins = CoinsField(required=False)
    flavour = forms.CharField(
        label="Flavour line",
        max_length=200,
        required=False,
        widget=forms.Textarea(
            attrs={
                "rows": 2,
                "placeholder": "Optional line the player reads, e.g. 'The oven sputters out.'",
            }
        ),
    )
    shown = forms.BooleanField(label="Show to players", required=False, initial=True)
    position = forms.IntegerField(
        min_value=1, help_text="Position in the outcome table, starting at 1."
    )

    def __init__(self, data, *, initial, max_position):
        super().__init__(data, initial=initial, auto_id="reward_%s")
        self.fields["position"] = forms.IntegerField(
            min_value=1, max_value=max_position, help_text=self.fields["position"].help_text
        )

    def clean_coins(self):
        coins = self.cleaned_data["coins"]
        if coins > MAX_INT:
            raise forms.ValidationError("The total is too large.")
        return coins

    def clean_flavour(self):
        # A flavour *line* must stay one line, even if a textarea let the
        # user press Enter.
        return " ".join(self.cleaned_data["flavour"].split())


class RewardItemForm(forms.Form):
    item_id = AvailableItemField(label="Item", queryset=Item.objects.none(), required=False)
    quantity = forms.IntegerField(min_value=1, max_value=MAX_INT, required=False)

    def __init__(self, *args, club, **kwargs):
        super().__init__(*args, **kwargs)
        cast(AvailableItemField, self.fields["item_id"]).queryset = available_items(
            club, self.initial.get("item_id")
        )
        self.fields["item_id"].widget = ItemPickerWidget(
            club=club, attrs={"placeholder": "Search items..."}
        )

    def clean(self):
        data = self.cleaned_data
        if data.get("quantity") and "item_id" in data and not data["item_id"]:
            self.add_error("item_id", "Select an item for this quantity.")
        return data


RewardItems = formset_factory(
    RewardItemForm, extra=1, max_num=MAX_ENTRY_ITEMS, validate_max=True, can_delete=True
)

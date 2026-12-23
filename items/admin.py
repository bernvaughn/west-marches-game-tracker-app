from django import forms
from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils.html import format_html

from core.admin_club import club_column
from core.admin_safety import DeleteBlockedByHistoryMixin
from ledger.models import LedgerLine

from .coin_range import validate_coin_range
from .enchanting import GeneratedItemLocked, ensure_hand_editable, is_generated
from .leaves_behind import MAX_LEAVES_BEHIND_QTY
from .models import (
    ClubWeightSettings,
    ContainerOpening,
    ContainerSlot,
    ContainerSlotOption,
    Enchantment,
    Item,
    ItemTag,
    RecentItemPick,
)
from .services import (
    StackedConversionError,
    _gate_choices,
    _gate_choices_for_tag,
    _gate_refusal_message,
    can_toggle_stacked,
    convert_to_stacked,
)


def _gate_block_reason(obj):
    if isinstance(obj, Item) and _gate_choices(obj).exists():
        return _gate_refusal_message(obj, "item")
    if isinstance(obj, ItemTag) and _gate_choices_for_tag(obj).exists():
        return _gate_refusal_message(obj, "tag")
    return ""


def _retire_block_reason(obj):
    """Return why ``obj`` cannot be retired (itself or a live generated item), or ``""``."""
    reason = _gate_block_reason(obj)
    if not reason and isinstance(obj, (Item, Enchantment)):
        for generated in obj.generated_items.filter(retired=False):
            reason = _gate_block_reason(generated)
            if reason:
                break
    return reason


class AdventureGateRetirementForm(forms.ModelForm):
    def clean(self):
        cleaned = super().clean()
        obj = self.instance
        if obj.pk and not obj.retired and cleaned.get("retired"):
            reason = _retire_block_reason(obj)
            if reason:
                self.add_error("retired", reason)
        return cleaned


def _report(modeladmin, request, verb, changed, skipped):
    if not skipped:
        modeladmin.message_user(request, f"{verb} {changed}.", messages.SUCCESS)
        return
    modeladmin.message_user(
        request,
        f"{verb} {changed}. Skipped {len(skipped)}: " + "; ".join(skipped),
        messages.WARNING,
    )


@admin.action(description="Retire selected", permissions=["change"])
def retire_selected(modeladmin, request, queryset):
    changed = 0
    skipped = []
    for obj in queryset:
        if obj.retired:
            skipped.append(f"{obj}: already retired")
        elif isinstance(obj, Item) and is_generated(obj):
            skipped.append(f"{obj}: generated item, edit the base item or enchantment instead")
        elif reason := _retire_block_reason(obj):
            skipped.append(reason)
        else:
            obj.retired = True
            obj.save(update_fields=["retired"])
            changed += 1
    _report(modeladmin, request, "Retired", changed, skipped)


@admin.action(description="Restore selected", permissions=["change"])
def restore_selected(modeladmin, request, queryset):
    changed = 0
    skipped = []
    for obj in queryset:
        if not obj.retired:
            skipped.append(f"{obj}: already active")
            continue
        if isinstance(obj, Item) and is_generated(obj):
            parts = []
            if obj.base_item.retired:
                parts.append(f'base "{obj.base_item.name}"')
            if obj.enchantment.retired:
                parts.append(f'enchantment "{obj.enchantment.name_pattern}"')
            if parts:
                skipped.append(
                    f'"{obj.name}" is generated from {", ".join(parts)}. '
                    "Restore it only when both parts are active again."
                )
                continue
        obj.retired = False
        obj.save(update_fields=["retired"])
        changed += 1
    _report(modeladmin, request, "Restored", changed, skipped)


class ItemAdminForm(AdventureGateRetirementForm):
    weight_units = forms.IntegerField(
        min_value=1,
        required=True,
        initial=1,
        label="Weight units",
        help_text="How many units the weight covers. 1 for a normal item.",
    )
    leaves_behind_qty = forms.IntegerField(
        min_value=1,
        max_value=MAX_LEAVES_BEHIND_QTY,
        required=False,
        initial=1,
        label="Leaves behind quantity",
        help_text="How many of the empty item each consumed unit leaves (1-99).",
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
            "value_cp",
            "retired",
            "is_container",
            "is_stacked",
            "no_starting_equipment",
            "unit_name",
            "value_units",
            "weight_hundredth_lb",
            "weight_units",
            "coins_min_cp",
            "coins_max_cp",
            "coins_round_cp",
            "leaves_behind",
            "leaves_behind_qty",
            "tags",
            "sync_warning",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Limit tag choices to the item's club
        if self.instance and self.instance.club_id:
            self.fields["tags"].queryset = ItemTag.objects.filter(club=self.instance.club)
            # Leaves-behind choices: active items of this club, never the item
            # itself, plus the current target so saving keeps it selected. A
            # generated item shows every field read-only, so the field is absent.
            if "leaves_behind" in self.fields:
                target_qs = Item.objects.filter(club=self.instance.club, retired=False)
                if self.instance.pk:
                    target_qs = target_qs.exclude(pk=self.instance.pk)
                    if self.instance.leaves_behind_id:
                        target_qs = target_qs | Item.objects.filter(
                            pk=self.instance.leaves_behind_id
                        )
                self.fields["leaves_behind"].queryset = target_qs.order_by("name")
        if self.instance and self.instance.pk and is_generated(self.instance):
            self.fields["sync_warning"].widget.attrs["readonly"] = True
            self.fields["sync_warning"].required = False

    def clean(self):
        try:
            ensure_hand_editable(self.instance)
        except GeneratedItemLocked as exc:
            raise forms.ValidationError(str(exc)) from exc
        cleaned = super().clean()
        if cleaned.get("is_stacked") and cleaned.get("is_container"):
            raise forms.ValidationError("An item is a container or stacked, never both.")
        if cleaned.get("is_stacked") and not cleaned.get("unit_name"):
            self.add_error("unit_name", "A stacked item needs a unit name.")
        if (
            self.instance.pk
            and not can_toggle_stacked(self.instance)
            and "is_stacked" in self.changed_data
        ):
            convert_url = reverse("admin:items_item_convert", args=[self.instance.pk])
            raise forms.ValidationError(
                format_html(
                    'This item is owned or in use, so "stacked" cannot be toggled here. '
                    '<a href="{}">Convert to stacked&hellip;</a>',
                    convert_url,
                )
            )
        # Validate coin range
        is_container = cleaned.get("is_container", False)
        coins_min = cleaned.get("coins_min_cp")
        coins_max = cleaned.get("coins_max_cp")
        coins_round = cleaned.get("coins_round_cp")
        # Skip if any of the three fields already has a field error
        if not (
            self.errors.get("coins_min_cp")
            or self.errors.get("coins_max_cp")
            or self.errors.get("coins_round_cp")
        ):
            # Refuse a range on a non-container
            if not is_container and (
                coins_min is not None or coins_max is not None or coins_round is not None
            ):
                if coins_round is not None and coins_min is None and coins_max is None:
                    self.add_error("coins_round_cp", "Only a container can have a coin range.")
                else:
                    self.add_error("coins_max_cp", "Only a container can have a coin range.")
            elif is_container:
                try:
                    validate_coin_range(coins_min, coins_max, coins_round)
                except ValidationError as e:
                    for key, msg_list in e.error_dict.items():
                        for msg in msg_list:
                            self.add_error(key, msg)
        # Validate weight_units for non-stacked items
        if not cleaned.get("is_stacked") and cleaned.get("weight_units", 1) != 1:
            self.add_error("weight_units", "A non-stacked item must have weight_units = 1.")
        # Leaves-behind target: same club, not itself, not retired, no loops.
        # The model clean() also covers this; the form error names the field.
        target = cleaned.get("leaves_behind")
        if target is not None and "leaves_behind" not in self.errors:
            from .leaves_behind import validate_leaves_behind_target

            try:
                validate_leaves_behind_target(self.instance, target)
            except ValidationError as exc:
                self.add_error("leaves_behind", exc.messages)
        if not target or not cleaned.get("leaves_behind_qty"):
            cleaned["leaves_behind_qty"] = 1
        return cleaned


class ConvertAdminForm(forms.Form):
    unit_name = forms.CharField(max_length=40, label="Unit name")
    factor = forms.IntegerField(min_value=1, initial=1, label="Factor")


class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class AdventureGateDeleteMixin:
    def get_deleted_objects(self, objs, request):
        deleted, counts, permissions, protected = super().get_deleted_objects(objs, request)
        if protected:
            reasons = [reason for obj in objs if (reason := _gate_block_reason(obj))]
            protected = reasons + protected
        return deleted, counts, permissions, protected


@admin.register(ItemTag)
class ItemTagAdmin(AdventureGateDeleteMixin, admin.ModelAdmin):
    form = AdventureGateRetirementForm
    actions = [retire_selected, restore_selected]
    list_display = ["name", "club", "retired", "created"]
    list_filter = ["club", "retired"]
    search_fields = ["name"]
    autocomplete_fields = ["club"]
    ordering = ["club", "name"]


@admin.register(Enchantment)
class EnchantmentAdmin(admin.ModelAdmin):
    form = AdventureGateRetirementForm
    actions = [retire_selected, restore_selected]
    list_display = ["name_pattern", "club", "rarity", "flat_cp", "retired"]
    list_filter = ["club", "rarity", "retired"]
    search_fields = ["name_pattern", "description"]
    autocomplete_fields = ["club"]
    filter_horizontal = [
        "tags_added",
        "tags_removed",
        "require_all",
        "require_any",
        "require_none",
    ]
    ordering = ["club", "name_pattern"]


@admin.register(Item)
class ItemAdmin(DeleteBlockedByHistoryMixin, AdventureGateDeleteMixin, admin.ModelAdmin):
    form = ItemAdminForm
    actions = ["convert_selected", retire_selected, restore_selected]
    list_display = ["name", "club", "rarity", "magic_type", "value_cp", "is_stacked"]
    list_filter = ["club", "rarity", "magic_type", "is_stacked", "no_starting_equipment"]
    search_fields = ["name", "description"]
    autocomplete_fields = ["club"]
    filter_horizontal = ["tags"]
    date_hierarchy = "club__created"
    ordering = ["-club__created"]

    def delete_block_reason(self, obj):
        if LedgerLine.objects.filter(item=obj).exists():
            return "This item is used by ledger lines, so it cannot be deleted."
        return ""

    def get_readonly_fields(self, request, obj=None):
        if obj is not None and is_generated(obj):
            return [f.name for f in self.model._meta.fields if f.name != "sync_warning"]
        return super().get_readonly_fields(request, obj)

    def change_view(self, request, object_id, form_url="", extra_context=None):
        obj = self.get_object(request, object_id)
        if obj is not None and is_generated(obj):
            messages.warning(
                request,
                f'"{obj.name}" is generated from its base item and enchantment. '
                "Edit those instead; this page only shows it.",
            )
        return super().change_view(
            request, object_id, form_url=form_url, extra_context=extra_context
        )

    def get_urls(self):
        urls = super().get_urls()
        custom = [
            path(
                "<int:pk>/convert/",
                self.admin_site.admin_view(self.convert_view),
                name="items_item_convert",
            ),
        ]
        return custom + urls

    def convert_view(self, request, pk):
        """Intermediate admin page: unit name and factor, then convert."""
        item = get_object_or_404(Item, pk=pk)
        if is_generated(item):
            messages.error(
                request,
                "Generated item; edit the base item or the enchantment instead.",
            )
            return HttpResponseRedirect(reverse("admin:items_item_changelist"))
        if request.method == "POST":
            form = ConvertAdminForm(request.POST)
            if form.is_valid():
                try:
                    convert_to_stacked(
                        item,
                        form.cleaned_data["factor"],
                        form.cleaned_data["unit_name"],
                        mark_srd_edit=True,
                    )
                    messages.success(request, f"Converted {item.name} to stacked.")
                    return HttpResponseRedirect(reverse("admin:items_item_changelist"))
                except StackedConversionError as exc:
                    messages.error(request, str(exc))
        form = ConvertAdminForm()
        context = dict(
            self.admin_site.each_context(request),
            item=item,
            form=form,
            opts=self.model._meta,
            action=False,
        )
        return TemplateResponse(request, "admin/items/convert_to_stacked.html", context)

    @admin.action(description="Convert selected item to stacked")
    def convert_selected(self, request, queryset):
        if not (request.user.is_superuser or request.user.has_perm("items.change_item")):
            self.message_user(
                request,
                "Only a superuser or a user with items.change_item can convert items.",
                level=messages.ERROR,
            )
            return None
        if queryset.count() != 1:
            self.message_user(request, "Select exactly one item to convert.", level=messages.ERROR)
            return None
        item = queryset.first()
        if is_generated(item):
            self.message_user(
                request,
                "Generated item; edit the base item or the enchantment instead.",
                level=messages.ERROR,
            )
            return None
        return HttpResponseRedirect(reverse("admin:items_item_convert", args=[item.pk]))


@admin.register(ContainerSlot)
class ContainerSlotAdmin(admin.ModelAdmin):
    row_club = club_column("container__club")
    list_display = ["container", "row_club", "position", "chance_pct", "unknown"]
    readonly_fields = ["row_club"]
    list_filter = ["container__club"]
    search_fields = ["container__name"]
    autocomplete_fields = ["container"]
    date_hierarchy = "container__club__created"
    ordering = ["container", "position"]


@admin.register(ContainerSlotOption)
class ContainerSlotOptionAdmin(admin.ModelAdmin):
    row_club = club_column("slot__container__club")
    list_display = ["slot", "row_club", "item", "qty_min", "qty_max", "weight"]
    readonly_fields = ["row_club"]
    list_filter = ["slot__container__club"]
    search_fields = ["item__name"]
    autocomplete_fields = ["slot", "item"]
    date_hierarchy = "slot__container__club__created"
    ordering = ["slot", "id"]


@admin.register(RecentItemPick)
class RecentItemPickAdmin(ReadOnlyAdmin):
    row_club = club_column("membership__club")
    list_display = ["membership", "row_club", "item", "used_at"]
    readonly_fields = ["row_club"]
    list_filter = ["membership__club"]
    search_fields = ["membership__user__email", "item__name"]
    date_hierarchy = "used_at"
    ordering = ["-used_at"]


@admin.register(ClubWeightSettings)
class ClubWeightSettingsAdmin(admin.ModelAdmin):
    list_display = ["club", "count_coin_weight"]
    list_filter = ["club"]
    search_fields = ["club__name"]
    raw_id_fields = ["club"]
    date_hierarchy = "club__created"
    ordering = ["club__name"]


@admin.register(ContainerOpening)
class ContainerOpeningAdmin(ReadOnlyAdmin):
    row_club = club_column("character__club")
    list_display = ["container", "row_club", "character", "created"]
    readonly_fields = ["row_club"]
    list_filter = ["character__club"]
    search_fields = ["container__name", "character__name"]
    date_hierarchy = "created"
    ordering = ["-created"]

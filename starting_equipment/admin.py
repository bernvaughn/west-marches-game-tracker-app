from django import forms
from django.contrib import admin, messages
from django.db import transaction

from core.admin_club import club_column

from .models import (
    MagicEntitlement,
    MagicItemRequest,
    MagicItemStartingOption,
    MagicStartingSlot,
    StartingEquipmentBackgroundEntry,
    StartingEquipmentBackgroundLine,
    StartingEquipmentClassEntry,
    StartingEquipmentClassLine,
    StartingEquipmentLevelCoins,
    StartingEquipmentRequest,
    StartingEquipmentTemplate,
)


class _LineAdminForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["coins_cp"].required = False

    def clean_coins_cp(self):
        return self.cleaned_data.get("coins_cp") or 0


class ClassLineAdminForm(_LineAdminForm):
    class Meta:
        model = StartingEquipmentClassLine
        fields = ["item", "quantity", "is_choice", "choice_group", "choice_option", "coins_cp"]


class BackgroundLineAdminForm(_LineAdminForm):
    class Meta:
        model = StartingEquipmentBackgroundLine
        fields = ["item", "quantity", "is_choice", "choice_group", "choice_option", "coins_cp"]


class StartingEquipmentClassLineInline(admin.TabularInline):
    model = StartingEquipmentClassLine
    extra = 0
    form = ClassLineAdminForm
    fields = ["item", "quantity", "is_choice", "choice_group", "choice_option", "coins_cp"]
    autocomplete_fields = ["item"]
    search_fields = ["item__name"]


class StartingEquipmentClassEntryInline(admin.StackedInline):
    model = StartingEquipmentClassEntry
    extra = 0
    fields = ["class_option", "min_level", "max_level", "coins_cp"]
    autocomplete_fields = ["class_option"]
    inlines = [StartingEquipmentClassLineInline]


class StartingEquipmentBackgroundLineInline(admin.TabularInline):
    model = StartingEquipmentBackgroundLine
    extra = 0
    form = BackgroundLineAdminForm
    fields = ["item", "quantity", "is_choice", "choice_group", "choice_option", "coins_cp"]
    autocomplete_fields = ["item"]
    search_fields = ["item__name"]


class StartingEquipmentBackgroundEntryInline(admin.StackedInline):
    model = StartingEquipmentBackgroundEntry
    extra = 0
    fields = ["background_option", "coins_cp"]
    autocomplete_fields = ["background_option"]
    inlines = [StartingEquipmentBackgroundLineInline]


class StartingEquipmentLevelCoinsInline(admin.StackedInline):
    model = StartingEquipmentLevelCoins
    extra = 0
    fields = ["level", "coins_cp", "coin_bag"]
    autocomplete_fields = ["coin_bag"]


class StartingEquipmentRequestInline(admin.StackedInline):
    model = StartingEquipmentRequest
    extra = 0
    fields = [
        "character",
        "item",
        "quantity",
        "note",
        "status",
        "decided_by",
        "decided_at",
        "decision_note",
    ]
    readonly_fields = ["created", "decided_by", "decided_at"]
    autocomplete_fields = ["character", "item"]
    search_fields = ["character__name", "item__name"]
    can_delete = False

    GUARDED = ("status", "decided_by", "decided_at", "decision_note")

    def get_readonly_fields(self, request, obj=None):
        base = list(super().get_readonly_fields(request, obj))
        if obj is not None:
            base += [f for f in self.GUARDED if f not in base]
        return base

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(StartingEquipmentTemplate)
class StartingEquipmentTemplateAdmin(admin.ModelAdmin):
    list_display = ["name", "club", "is_active", "created"]
    list_filter = ["club", "is_active"]
    search_fields = ["name", "description"]
    autocomplete_fields = ["club"]
    list_select_related = ["club"]
    date_hierarchy = "created"
    ordering = ["-created"]
    inlines = [
        StartingEquipmentClassEntryInline,
        StartingEquipmentBackgroundEntryInline,
        StartingEquipmentLevelCoinsInline,
    ]
    actions = ["make_active_template"]

    def _turn_off_others(self, template):
        return (
            StartingEquipmentTemplate.objects.filter(club_id=template.club_id, is_active=True)
            .exclude(pk=template.pk)
            .update(is_active=False)
        )

    @admin.action(
        description="Make the active template for its club",
        permissions=["change"],
    )
    def make_active_template(self, request, queryset):
        if queryset.count() != 1:
            self.message_user(request, "Select exactly one template.", messages.ERROR)
            return
        template = queryset.select_related("club").get()
        if template.is_active:
            self.message_user(
                request, f"Template '{template.name}' is already active.", messages.INFO
            )
            return
        with transaction.atomic():
            self._turn_off_others(template)
            template.is_active = True
            template.save(update_fields=["is_active", "updated"])
        self.message_user(
            request,
            f"Template '{template.name}' is now the active template for {template.club}.",
            messages.SUCCESS,
        )

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if obj.is_active:
            turned_off = self._turn_off_others(obj)
            if turned_off:
                self.message_user(
                    request,
                    f"Turned off {turned_off} other templates for {obj.club}.",
                    messages.INFO,
                )


@admin.register(StartingEquipmentClassEntry)
class StartingEquipmentClassEntryAdmin(admin.ModelAdmin):
    row_club = club_column("template__club")
    list_display = ["template", "class_option", "min_level", "max_level", "coins_cp", "row_club"]
    readonly_fields = ["row_club"]
    list_filter = ["template__club", "template"]
    search_fields = ["class_option__name"]
    autocomplete_fields = ["template", "class_option"]
    list_select_related = ["template", "class_option", "template__club"]
    ordering = ["template", "class_option"]
    inlines = [StartingEquipmentClassLineInline]


@admin.register(StartingEquipmentClassLine)
class StartingEquipmentClassLineAdmin(admin.ModelAdmin):
    row_club = club_column("class_entry__template__club")
    list_display = ["class_entry", "item", "quantity", "is_choice", "choice_group", "row_club"]
    readonly_fields = ["row_club"]
    list_filter = ["class_entry__template__club", "class_entry__template"]
    autocomplete_fields = ["class_entry", "item"]
    list_select_related = [
        "class_entry__template",
        "class_entry__class_option",
        "item",
        "class_entry__template__club",
    ]
    ordering = ["class_entry", "item"]
    search_fields = ["item__name"]


@admin.register(StartingEquipmentBackgroundEntry)
class StartingEquipmentBackgroundEntryAdmin(admin.ModelAdmin):
    row_club = club_column("template__club")
    list_display = ["template", "background_option", "coins_cp", "row_club"]
    readonly_fields = ["row_club"]
    list_filter = ["template__club", "template"]
    search_fields = ["background_option__name"]
    autocomplete_fields = ["template", "background_option"]
    list_select_related = ["template", "background_option", "template__club"]
    ordering = ["template", "background_option"]
    inlines = [StartingEquipmentBackgroundLineInline]


@admin.register(StartingEquipmentBackgroundLine)
class StartingEquipmentBackgroundLineAdmin(admin.ModelAdmin):
    row_club = club_column("background_entry__template__club")
    list_display = ["background_entry", "item", "quantity", "is_choice", "choice_group", "row_club"]
    readonly_fields = ["row_club"]
    list_filter = ["background_entry__template__club", "background_entry__template"]
    autocomplete_fields = ["background_entry", "item"]
    list_select_related = [
        "background_entry__template",
        "background_entry__background_option",
        "item",
        "background_entry__template__club",
    ]
    ordering = ["background_entry", "item"]
    search_fields = ["item__name"]


@admin.register(StartingEquipmentLevelCoins)
class StartingEquipmentLevelCoinsAdmin(admin.ModelAdmin):
    row_club = club_column("template__club")
    list_display = ["template", "level", "coins_cp", "coin_bag", "row_club"]
    readonly_fields = ["row_club"]
    list_filter = ["template__club", "template"]
    search_fields = ["level"]
    autocomplete_fields = ["template", "coin_bag"]
    list_select_related = ["template", "coin_bag", "template__club"]
    ordering = ["template", "level"]


@admin.register(MagicItemStartingOption)
class MagicItemStartingOptionAdmin(admin.ModelAdmin):
    row_club = club_column("template__club")
    list_display = ["template", "item", "max_per_character", "row_club"]
    readonly_fields = ["row_club"]
    list_filter = ["template__club", "template"]
    autocomplete_fields = ["template", "item"]
    list_select_related = ["template", "item", "template__club"]
    ordering = ["template", "item"]
    search_fields = ["item__name"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(MagicEntitlement)
class MagicEntitlementAdmin(admin.ModelAdmin):
    row_club = club_column("template__club")
    list_display = ["template", "min_level", "max_level", "rarity", "count", "row_club"]
    readonly_fields = ["row_club"]
    list_filter = ["template__club", "template", "rarity"]
    autocomplete_fields = ["template"]
    list_select_related = ["template", "template__club"]
    ordering = ["template", "min_level", "rarity"]
    search_fields = ["template__name"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(StartingEquipmentRequest)
class StartingEquipmentRequestAdmin(admin.ModelAdmin):
    list_display = ["character", "club", "item", "quantity", "status", "created", "decided_by"]
    list_filter = ["club", "status"]
    search_fields = ["character__name", "item__name", "note"]
    autocomplete_fields = ["club", "character", "item"]
    raw_id_fields = ["message"]
    list_select_related = ["character", "club", "item", "decided_by"]
    date_hierarchy = "created"
    ordering = ["-created"]
    readonly_fields = ["created", "decided_by", "decided_at"]

    GUARDED = ("status", "decided_by", "decided_at", "decision_note")

    def get_readonly_fields(self, request, obj=None):
        base = list(super().get_readonly_fields(request, obj))
        if obj is not None:
            base += [f for f in self.GUARDED if f not in base]
        return base

    def has_delete_permission(self, request, obj=None):
        if obj is None:
            return super().has_delete_permission(request, obj)
        return (
            obj.status == StartingEquipmentRequest.Status.PENDING
            and super().has_delete_permission(request, obj)
        )


@admin.register(MagicStartingSlot)
class MagicStartingSlotAdmin(admin.ModelAdmin):
    row_club = club_column("character__club")
    list_display = ["character", "rarity", "position", "state", "item", "request", "row_club"]
    readonly_fields = ["row_club"]
    list_filter = ["state", "rarity", "character__club"]
    search_fields = ["character__name", "item__name"]
    list_select_related = ["character", "item", "request", "character__club"]
    ordering = ["character", "rarity", "position"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(MagicItemRequest)
class MagicItemRequestAdmin(admin.ModelAdmin):
    list_display = ["name", "character", "club", "status", "decided_by", "created"]
    list_filter = ["status", "club"]
    search_fields = ["name", "character__name", "description"]
    list_select_related = ["character", "club", "decided_by"]
    date_hierarchy = "created"
    ordering = ["-created"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

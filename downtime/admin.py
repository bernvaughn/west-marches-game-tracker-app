from django.contrib import admin

from .models import (
    AdventureChoice,
    AdventureOutcome,
    AdventurePrompt,
    AdventureRun,
    AdventureRunStep,
    DowntimeAction,
    DowntimeEntry,
    DowntimeEntryItem,
    DowntimePointEntry,
    DowntimePointRequest,
    DowntimeResult,
)


class ReadOnlyAdmin(admin.ModelAdmin):
    """Base admin that disables add, change, and delete."""

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(DowntimePointEntry)
class DowntimePointEntryAdmin(ReadOnlyAdmin):
    list_display = ["character", "delta", "kind", "date", "created_by"]
    list_filter = ["character__club", "kind"]
    search_fields = ["character__name", "note", "source"]
    date_hierarchy = "date"
    ordering = ["-date", "-id"]


@admin.register(DowntimeAction)
class DowntimeActionAdmin(admin.ModelAdmin):
    list_display = ["name", "club", "cost", "start_date", "end_date"]
    list_filter = ["club"]
    search_fields = ["name"]
    date_hierarchy = "start_date"
    ordering = ["name"]
    autocomplete_fields = ["club"]


@admin.register(DowntimeEntry)
class DowntimeEntryAdmin(admin.ModelAdmin):
    list_display = ["action", "label", "weight", "coins", "outcome", "shown", "order"]
    list_filter = ["action__club", "shown"]
    search_fields = ["label", "flavour"]
    autocomplete_fields = ["action", "outcome"]
    ordering = ["action", "order"]
    actions = ["show_to_players", "hide_from_players"]

    @admin.action(description="Show to players", permissions=["change"])
    def show_to_players(self, request, queryset):
        count = queryset.update(shown=True)
        self.message_user(request, f"Shown to players: {count}.")

    @admin.action(description="Hide from players", permissions=["change"])
    def hide_from_players(self, request, queryset):
        count = queryset.update(shown=False)
        self.message_user(request, f"Hidden from players: {count}.")


@admin.register(DowntimeEntryItem)
class DowntimeEntryItemAdmin(admin.ModelAdmin):
    list_display = ["entry", "item", "quantity"]
    list_filter = ["entry__action__club"]
    search_fields = ["item__name"]
    autocomplete_fields = ["entry", "item"]
    ordering = ["entry", "id"]


@admin.register(DowntimeResult)
class DowntimeResultAdmin(ReadOnlyAdmin):
    list_display = ["character", "action", "entry", "created"]
    list_filter = ["character__club"]
    search_fields = ["character__name", "action__name"]
    date_hierarchy = "created"
    ordering = ["-created"]


@admin.register(DowntimePointRequest)
class DowntimePointRequestAdmin(admin.ModelAdmin):
    list_display = ["club", "requested_by", "points", "status", "created"]
    list_filter = ["club", "status"]
    search_fields = ["requested_by__user__email", "note"]
    date_hierarchy = "created"
    ordering = ["-created"]
    autocomplete_fields = ["club", "requested_by", "decided_by"]

    def get_readonly_fields(self, request, obj=None):
        base = list(super().get_readonly_fields(request, obj))
        if obj is not None:
            base += ["status", "decided_by", "decided_at"]
        return base

    def has_delete_permission(self, request, obj=None):
        if obj is None:
            return super().has_delete_permission(request, obj)
        return obj.status == DowntimePointRequest.Status.PENDING and super().has_delete_permission(
            request, obj
        )


@admin.register(AdventurePrompt)
class AdventurePromptAdmin(admin.ModelAdmin):
    list_display = ["action", "text", "order", "is_root"]
    list_filter = ["action__club", "is_root"]
    search_fields = ["text"]
    autocomplete_fields = ["action"]
    ordering = ["order"]


@admin.register(AdventureChoice)
class AdventureChoiceAdmin(admin.ModelAdmin):
    list_display = ["prompt", "label", "hint", "order", "gate_kind"]
    list_filter = ["prompt__action__club", "gate_kind"]
    search_fields = ["label", "hint"]
    autocomplete_fields = ["prompt", "next_prompt", "outcome"]
    ordering = ["order"]


@admin.register(AdventureOutcome)
class AdventureOutcomeAdmin(admin.ModelAdmin):
    list_display = ["action", "id"]
    list_filter = ["action__club"]
    search_fields = ["action__name"]
    autocomplete_fields = ["action"]


class AdventureRunStepInline(admin.TabularInline):
    model = AdventureRunStep
    fields = ["order", "prompt_text", "choice_label"]
    readonly_fields = fields
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(AdventureRun)
class AdventureRunAdmin(ReadOnlyAdmin):
    inlines = [AdventureRunStepInline]
    list_display = ["character", "action", "current_prompt", "result", "created"]
    list_filter = ["character__club", "action"]
    search_fields = ["character__name", "action__name"]
    date_hierarchy = "created"
    ordering = ["-created"]


@admin.register(AdventureRunStep)
class AdventureRunStepAdmin(ReadOnlyAdmin):
    list_display = ["run", "order", "prompt_text", "choice_label"]
    list_filter = ["run"]
    search_fields = ["prompt_text", "choice_label"]
    ordering = ["run", "order"]

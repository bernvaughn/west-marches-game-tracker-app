from django.contrib import admin

from core.admin_club import club_column

from .models import (
    AdventureChoice,
    AdventureOutcome,
    AdventurePrompt,
    AdventureRun,
    AdventureRunStep,
    ClearedHeldPoints,
    DowntimeAction,
    DowntimeEntry,
    DowntimeEntryItem,
    DowntimePointEntry,
    DowntimePointRequest,
    DowntimeResult,
    SavingGoal,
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
    row_club = club_column("character__club")
    list_display = ["character", "delta", "kind", "date", "created_by", "row_club"]
    readonly_fields = ["row_club"]
    list_select_related = ["character__club", "character", "created_by"]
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
    row_club = club_column("action__club")
    list_display = ["action", "label", "weight", "coins", "outcome", "shown", "order", "row_club"]
    readonly_fields = ["row_club"]
    list_select_related = ["action__club", "outcome"]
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
    row_club = club_column("entry__action__club")
    list_display = ["entry", "item", "quantity", "row_club"]
    readonly_fields = ["row_club"]
    list_select_related = ["entry__action__club", "item"]
    list_filter = ["entry__action__club"]
    search_fields = ["item__name"]
    autocomplete_fields = ["entry", "item"]
    ordering = ["entry", "id"]


@admin.register(DowntimeResult)
class DowntimeResultAdmin(ReadOnlyAdmin):
    row_club = club_column("character__club")
    list_display = ["character", "action", "entry", "created", "row_club"]
    readonly_fields = ["row_club"]
    list_select_related = ["character__club", "action", "entry"]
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
    row_club = club_column("action__club")
    list_display = ["action", "text", "order", "is_root", "row_club"]
    readonly_fields = ["row_club"]
    list_select_related = ["action__club"]
    list_filter = ["action__club", "is_root"]
    search_fields = ["text"]
    autocomplete_fields = ["action"]
    ordering = ["order"]


@admin.register(AdventureChoice)
class AdventureChoiceAdmin(admin.ModelAdmin):
    row_club = club_column("prompt__action__club")
    list_display = ["prompt", "label", "hint", "order", "gate_kind", "row_club"]
    readonly_fields = ["row_club"]
    list_select_related = ["prompt__action__club"]
    list_filter = ["prompt__action__club", "gate_kind"]
    search_fields = ["label", "hint"]
    autocomplete_fields = ["prompt", "next_prompt", "outcome", "gate_item", "gate_tag"]
    ordering = ["order"]


@admin.register(AdventureOutcome)
class AdventureOutcomeAdmin(admin.ModelAdmin):
    row_club = club_column("action__club")
    list_display = ["action", "id", "row_club"]
    readonly_fields = ["row_club"]
    list_select_related = ["action__club"]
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
    row_club = club_column("action__club")
    list_display = ["character", "action", "current_prompt", "result", "created", "row_club"]
    readonly_fields = ["row_club"]
    list_select_related = ["action__club", "character", "current_prompt"]
    list_filter = ["action__club", "action"]
    search_fields = ["character__name", "action__name"]
    date_hierarchy = "created"
    ordering = ["-created"]


@admin.register(AdventureRunStep)
class AdventureRunStepAdmin(ReadOnlyAdmin):
    row_club = club_column("run__action__club")
    list_display = ["run", "order", "prompt_text", "choice_label", "row_club"]
    readonly_fields = ["row_club"]
    list_select_related = ["run__action__club"]
    list_filter = ["run__action__club", "run"]
    search_fields = ["prompt_text", "choice_label"]
    ordering = ["run", "order"]


@admin.register(SavingGoal)
class SavingGoalAdmin(ReadOnlyAdmin):
    list_display = ["character", "action", "set_at", "club"]
    list_filter = ["club"]
    list_select_related = ["character", "action", "club"]
    search_fields = ["character__name", "action__name"]


@admin.register(ClearedHeldPoints)
class ClearedHeldPointsAdmin(ReadOnlyAdmin):
    list_display = ["character_name", "line", "points", "cleared_by", "cleared_at", "club"]
    list_filter = ["club", "line"]
    list_select_related = ["club", "cleared_by"]
    search_fields = ["character_name", "reason", "source"]
    ordering = ["-cleared_at", "-pk"]

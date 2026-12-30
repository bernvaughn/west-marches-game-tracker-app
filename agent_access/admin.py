from django.contrib import admin

from core.admin_club import club_column

from .models import (
    AgentConnection,
    ProposedBatch,
    ProposedChange,
    ProposedItem,
    ProposedLine,
    SiteFeedbackToken,
    SiteFeedbackTokenAudit,
    TokenAuditLog,
)


class PendingOnlyDeleteMixin:
    """Allow delete only when the object is pending (or obj is None for changelist)."""

    def has_delete_permission(self, request, obj=None):
        perm = super().has_delete_permission(request, obj)
        if obj is None:
            return perm
        # Each model has its own Status enum; subclasses will override or we check dynamically
        return perm and obj.status in (
            ProposedBatch.Status.PENDING,
            ProposedItem.Status.PENDING,
            ProposedChange.Status.PENDING,
        )


@admin.register(TokenAuditLog)
class TokenAuditLogAdmin(admin.ModelAdmin):
    list_display = ["action", "user", "club", "connection", "timestamp"]
    list_filter = ["action", "club", "timestamp"]
    search_fields = ["user__email", "user__display_name", "connection__label"]
    date_hierarchy = "timestamp"
    ordering = ["-timestamp"]
    autocomplete_fields = ["user", "club", "connection"]
    readonly_fields = ["timestamp"]
    list_select_related = ["user", "club", "connection"]


@admin.register(AgentConnection)
class AgentConnectionAdmin(admin.ModelAdmin):
    list_display = ["label", "user", "club", "kind", "created"]
    list_filter = ["club", "kind"]
    search_fields = ["label", "user__email"]
    date_hierarchy = "created"
    ordering = ["-created"]
    autocomplete_fields = ["user", "club", "oauth_application"]
    readonly_fields = ["created", "token_prefix", "last_used_at"]
    exclude = ["token_hash"]
    list_select_related = ["user", "club"]


class ProposedLineInline(admin.TabularInline):
    model = ProposedLine
    extra = 0
    show_change_link = True
    autocomplete_fields = ["item", "character", "proposed_item", "enchantment"]

    def _batch_pending(self, request, obj=None):
        return obj is None or obj.status == ProposedBatch.Status.PENDING

    def has_add_permission(self, request, obj=None):
        return self._batch_pending(request, obj) and super().has_add_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._batch_pending(request, obj) and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return self._batch_pending(request, obj) and super().has_delete_permission(request, obj)


@admin.register(ProposedBatch)
class ProposedBatchAdmin(PendingOnlyDeleteMixin, admin.ModelAdmin):
    list_display = ["id", "club", "connection", "user", "date", "status", "created"]
    list_filter = ["club", "status"]
    search_fields = ["connection__label", "user__email", "idempotency_key"]
    date_hierarchy = "created"
    ordering = ["-created"]
    autocomplete_fields = ["club", "connection", "user", "confirmed_by", "reversed_by"]
    readonly_fields = ["created", "confirmed_at", "reversed_at"]
    inlines = [ProposedLineInline]
    list_select_related = ["club", "connection", "user"]

    def get_readonly_fields(self, request, obj=None):
        base = list(super().get_readonly_fields(request, obj))
        if obj is not None:
            return base + ["status", "confirmed_by", "reversed_by"]
        return base

    def has_delete_permission(self, request, obj=None):
        perm = super().has_delete_permission(request, obj)
        if obj is None:
            return perm
        return perm and obj.status == ProposedBatch.Status.PENDING


@admin.register(ProposedItem)
class ProposedItemAdmin(PendingOnlyDeleteMixin, admin.ModelAdmin):
    list_display = ["name", "club", "status", "batch", "created"]
    list_filter = ["club", "status"]
    search_fields = ["name"]
    date_hierarchy = "created"
    ordering = ["-created"]
    autocomplete_fields = ["club", "approved_item", "batch", "connection"]
    readonly_fields = ["created"]
    list_select_related = ["club", "batch"]

    def get_readonly_fields(self, request, obj=None):
        base = list(super().get_readonly_fields(request, obj))
        if obj is not None:
            return base + ["status", "approved_item"]
        return base

    def has_delete_permission(self, request, obj=None):
        perm = super().has_delete_permission(request, obj)
        if obj is None:
            return perm
        return perm and obj.status == ProposedItem.Status.PENDING


@admin.register(ProposedLine)
class ProposedLineAdmin(admin.ModelAdmin):
    row_club = club_column("batch__club")
    list_display = ["batch", "row_club", "character", "item", "quantity", "coins", "date"]
    readonly_fields = ["row_club"]
    list_filter = ["batch__club"]
    search_fields = ["character__name", "item__name"]
    ordering = ["-batch__created"]
    autocomplete_fields = ["batch", "character", "item", "proposed_item", "enchantment"]
    list_select_related = ["batch", "batch__club", "character", "item"]


@admin.register(ProposedChange)
class ProposedChangeAdmin(PendingOnlyDeleteMixin, admin.ModelAdmin):
    list_display = ["id", "club", "connection", "kind", "status", "created"]
    list_filter = ["club", "kind", "status"]
    search_fields = ["connection__label", "idempotency_key", "note"]
    date_hierarchy = "created"
    ordering = ["-created"]
    autocomplete_fields = [
        "club",
        "connection",
        "approved_by",
        "rejected_by",
        "reversed_by",
        "site_feedback",
        "parent",
    ]
    raw_id_fields = ["target_content_type"]
    readonly_fields = [
        "created",
        "approved_at",
        "rejected_at",
        "reversed_at",
        "payload",
        "before",
        "applied",
    ]
    list_select_related = ["club", "connection"]

    def get_readonly_fields(self, request, obj=None):
        base = list(super().get_readonly_fields(request, obj))
        if obj is not None:
            return base + ["status", "approved_by", "rejected_by", "reversed_by"]
        return base

    def has_delete_permission(self, request, obj=None):
        perm = super().has_delete_permission(request, obj)
        if obj is None:
            return perm
        return perm and obj.status == ProposedChange.Status.PENDING


class _ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(SiteFeedbackToken)
class SiteFeedbackTokenAdmin(_ReadOnlyAdmin):
    list_display = ["label", "token_prefix", "created_by", "created", "expires_at", "revoked_at"]
    search_fields = ["label", "token_prefix"]
    ordering = ["-created"]
    fields = [
        "label",
        "created_by",
        "token_prefix",
        "created",
        "expires_at",
        "last_used_at",
        "revoked_at",
        "revoked_by",
    ]


@admin.register(SiteFeedbackTokenAudit)
class SiteFeedbackTokenAuditAdmin(_ReadOnlyAdmin):
    list_display = ["token", "action", "tool", "user", "timestamp"]
    list_filter = ["action"]
    search_fields = ["token__label", "tool"]
    ordering = ["-timestamp"]
    list_select_related = ["token", "user"]

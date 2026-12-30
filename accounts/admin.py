from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from core.admin_club import club_column
from core.admin_safety import DeleteBlockedByHistoryMixin

from .models import (
    Club,
    ClubInviteLink,
    ClubPosterSettings,
    ClubTransfer,
    HintDismissal,
    JoinRequest,
    Membership,
    Message,
    NavPin,
    PasswordHistory,
    SiteFeedback,
    SiteFeedbackStatusChange,
    SiteSettings,
    StarterPiece,
    User,
    WhitelistEntry,
)


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    ordering = ["email"]
    list_display = ["email", "display_name", "is_staff", "is_active"]
    search_fields = ["email", "display_name"]
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Profile", {"fields": ("display_name", "must_change_password")}),
        (
            "Permissions",
            {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")},
        ),
        ("Dates", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (
            None,
            {"classes": ("wide",), "fields": ("email", "display_name", "password1", "password2")},
        ),
    )


@admin.register(Club)
class ClubAdmin(DeleteBlockedByHistoryMixin, admin.ModelAdmin):
    list_display = ["name", "slug", "created"]
    search_fields = ["name", "slug"]
    autocomplete_fields = ["owner"]
    date_hierarchy = "created"
    ordering = ["name"]

    def delete_block_reason(self, obj):
        if obj.characters.exists() or obj.ledger_entries.exists():
            return "This club has characters or ledger entries, so it cannot be deleted."
        return ""


@admin.register(Membership)
class MembershipAdmin(admin.ModelAdmin):
    list_display = ["user", "club", "is_club_admin", "is_game_master", "created"]
    list_filter = ["club", "is_club_admin", "is_game_master"]
    search_fields = ["user__email", "user__display_name", "club__name"]
    autocomplete_fields = ["user", "club", "deactivated_by"]
    date_hierarchy = "created"
    ordering = ["-created"]


@admin.register(WhitelistEntry)
class WhitelistEntryAdmin(admin.ModelAdmin):
    list_display = ["email", "club", "created"]
    list_filter = ["club"]
    search_fields = ["email"]
    autocomplete_fields = ["club"]
    date_hierarchy = "created"
    ordering = ["-created"]


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ["id", "club", "sender", "character", "kind", "status", "created"]
    list_filter = ["club", "kind", "status"]
    search_fields = ["body", "sender__user__email", "character__name"]
    autocomplete_fields = ["club", "sender", "character", "replied_by"]
    date_hierarchy = "created"
    ordering = ["-created"]


@admin.register(SiteFeedback)
class SiteFeedbackAdmin(admin.ModelAdmin):
    list_display = ["kind", "status", "user", "club", "created"]
    list_filter = ["club", "kind", "status"]
    search_fields = ["body", "user__email", "club__name"]
    autocomplete_fields = [
        "user",
        "club",
        "status_changed_by",
        "status_changed_by_token",
        "previous_report",
    ]
    date_hierarchy = "created"
    ordering = ["-created"]


@admin.register(SiteSettings)
class SiteSettingsAdmin(admin.ModelAdmin):
    list_display = ["donate_url"]
    search_fields = ["donate_url"]
    ordering = ["-pk"]


class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(PasswordHistory)
class PasswordHistoryAdmin(ReadOnlyAdmin):
    list_display = ["user", "created"]
    list_filter = ["user"]
    search_fields = ["user__email", "user__display_name"]
    date_hierarchy = "created"
    ordering = ["-created"]
    autocomplete_fields = ["user"]


@admin.register(ClubTransfer)
class ClubTransferAdmin(ReadOnlyAdmin):
    """The log of club transfers."""

    list_display = [
        "club_name",
        "club",
        "from_owner",
        "to_owner",
        "status",
        "created_at",
        "decided_at",
    ]
    list_filter = ["status", "club"]
    search_fields = ["club_name", "from_owner__email", "to_owner__email"]
    ordering = ["-created_at"]


@admin.register(ClubInviteLink)
class ClubInviteLinkAdmin(ReadOnlyAdmin):
    """Invite links clubs have made."""

    list_display = ["club", "label", "created_by", "created_at", "expires_at", "disabled_at"]
    list_filter = ["club"]
    search_fields = ["club__name", "label"]
    ordering = ["-created_at"]


@admin.register(ClubPosterSettings)
class ClubPosterSettingsAdmin(ReadOnlyAdmin):
    """Which club numbers each club's invite poster shows."""

    list_display = ["club", "updated_at"]
    list_filter = ["club"]
    search_fields = ["club__name"]


@admin.register(JoinRequest)
class JoinRequestAdmin(ReadOnlyAdmin):
    """Requests to join a club and email offers."""

    list_display = ["club", "user", "source", "status", "created_at", "decided_at"]
    list_filter = ["source", "status", "club"]
    search_fields = ["club__name", "user__email"]
    ordering = ["-created_at"]


@admin.register(NavPin)
class NavPinAdmin(ReadOnlyAdmin):
    """A member's pinned home links (read-only log)."""

    row_club = club_column("membership__club")
    list_display = ["membership", "row_club", "url_name", "position"]
    readonly_fields = ["row_club"]
    list_select_related = ["membership__user", "membership__club"]
    list_filter = ["membership__club"]
    search_fields = ["membership__user__email", "url_name"]
    autocomplete_fields = ["membership"]
    ordering = ["membership", "position"]


@admin.register(HintDismissal)
class HintDismissalAdmin(ReadOnlyAdmin):
    """Dashboard hints that members hid (read-only log)."""

    list_display = ["membership", "club", "character", "key", "dismissed_at"]
    list_filter = ["club"]
    list_select_related = ["membership__user", "club", "character"]
    search_fields = ["membership__user__email", "key"]


@admin.register(SiteFeedbackStatusChange)
class SiteFeedbackStatusChangeAdmin(ReadOnlyAdmin):
    """Who changed a site feedback status, with the note and link (read-only)."""

    row_club = club_column("feedback__club")
    list_display = ["feedback", "row_club", "from_status", "to_status", "changed_by", "created"]
    readonly_fields = ["row_club"]
    list_filter = ["to_status", "feedback__club"]
    search_fields = ["note", "feedback__body"]
    ordering = ["-created"]
    list_select_related = ["feedback", "feedback__club", "changed_by", "changed_by_token"]


@admin.register(StarterPiece)
class StarterPieceAdmin(ReadOnlyAdmin):
    """Which starter pieces a club got and their state (read-only)."""

    list_display = ["club", "key", "status", "changed_at"]
    list_filter = ["status", "key", "club"]
    search_fields = ["club__name"]
    list_select_related = ["club"]
    ordering = ["club", "key"]

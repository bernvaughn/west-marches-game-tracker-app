from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied

from accounts.permissions import is_club_admin
from core.admin_club import club_column
from core.admin_safety import DeleteBlockedByHistoryMixin
from starting_equipment.lock import (
    StartingItemsMarkError,
    mark_starting_items_done,
    starting_items_done,
    undo_starting_items_done,
)
from starting_equipment.models import MagicStartingSlot

from .models import (
    ABILITY_GROUPS,
    Character,
    CharacterAddedClass,
    CharacterLevelChange,
    CharacterStatusChange,
    FavoriteItem,
    ItemNote,
    JunkMark,
    SelectedCharacter,
)


class MagicStartingSlotInline(admin.TabularInline):
    """Read-only view of a character's magic starting item slots."""

    model = MagicStartingSlot
    extra = 0
    can_delete = False
    fields = ["rarity", "position", "state", "item", "request"]
    readonly_fields = ["rarity", "position", "state", "item", "request"]
    show_change_link = True

    def has_add_permission(self, request, obj=None):
        return False


class CharacterAddedClassInline(admin.TabularInline):
    """Added classes of a character.

    Edits here skip the level history and the level sum. Use the Classes page.
    """

    model = CharacterAddedClass
    extra = 0
    fields = ["character_class", "levels", "position", "added_at"]
    readonly_fields = ["added_at"]
    autocomplete_fields = ["character_class"]


class CharacterLevelChangeInline(admin.TabularInline):
    """Read-only level history."""

    model = CharacterLevelChange
    extra = 0
    can_delete = False
    fields = [
        "at",
        "kind",
        "class_name",
        "total_before",
        "total_after",
        "classes_before",
        "classes_after",
        "by",
        "note",
    ]
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Character)
class CharacterAdmin(DeleteBlockedByHistoryMixin, admin.ModelAdmin):
    list_display = ["name", "club", "owner", "level", "char_class", "died_on", "archived_at"]
    list_filter = ["club", "level", "died_on", "archived_at"]
    search_fields = ["name", "char_class"]
    autocomplete_fields = ["club", "owner", "species_option", "class_option", "background_option"]
    list_select_related = [
        "club",
        "owner__user",
        "species_option",
        "class_option",
        "background_option",
    ]
    readonly_fields = [
        "last_printed_at",
        "personality_bonus_given",
        "appearance_bonus_given",
        "created",
        "magic_slots_summary",
        "magic_claim_done",
        "inventory_locked",
        "starting_items_marked_done_by",
        "starting_items_marked_done_at",
    ]
    inlines = [MagicStartingSlotInline, CharacterAddedClassInline, CharacterLevelChangeInline]
    date_hierarchy = "created"
    ordering = ["-created"]
    actions = ["mark_starting_items_done_action", "undo_starting_items_mark_action"]

    def delete_block_reason(self, obj):
        if obj.ledger_entries.exists() or obj.status_changes.exists() or obj.level_changes.exists():
            return "This character has ledger entries or status changes, so it cannot be deleted."
        return ""

    def _ability_fieldsets():
        """Physical and Mental fieldsets built from the one ABILITY_GROUPS source."""
        return [(name, {"fields": list(fields)}) for name, fields in ABILITY_GROUPS]

    fieldsets = [
        (
            "Identity",
            {
                "fields": [
                    "club",
                    "owner",
                    "name",
                    "rules_edition",
                    "pronouns",
                    "alignment",
                    "description",
                    "physical_description",
                    "personality_traits",
                    "ideals",
                    "bonds",
                    "flaws",
                    "personality_bonus_given",
                    "appearance_bonus_given",
                ]
            },
        ),
        (
            "Build",
            {
                "fields": [
                    "species_option",
                    "species",
                    "class_option",
                    "char_class",
                    "background_option",
                    "background",
                    "level",
                    "xp",
                    "armor_class",
                    "max_hp",
                    "carrying_capacity_lb",
                    "perception_bonus",
                ]
            },
        ),
        *_ability_fieldsets(),
        (
            "Status",
            {
                "fields": [
                    "shop_open",
                    "starting_equipment_claimed",
                    "magic_slots_summary",
                    "magic_claim_done",
                    "inventory_locked",
                    "starting_items_marked_done_by",
                    "starting_items_marked_done_at",
                    "died_on",
                    "death_note",
                    "archived_at",
                    "last_printed_at",
                    "created",
                ]
            },
        ),
    ]

    @admin.display(description="Magic slots")
    def magic_slots_summary(self, obj):
        """Return a short summary of the character's magic starting slots."""
        slots = obj.magic_slots.all()
        if not slots:
            return "No slots"
        total = slots.count()
        picked = slots.filter(state=MagicStartingSlot.State.PICKED).count()
        open_count = slots.filter(state=MagicStartingSlot.State.OPEN).count()
        requested = slots.filter(state=MagicStartingSlot.State.REQUESTED).count()
        return f"{picked}/{total} picked, {open_count} open, {requested} requested"

    @admin.display(boolean=True, description="Magic claim done")
    def magic_claim_done(self, obj):
        """Whether the magic starting step is done for this character."""
        from starting_equipment.magic import magic_claim_done

        return magic_claim_done(obj)

    @admin.display(boolean=True, description="Inventory locked")
    def inventory_locked(self, obj):
        """Whether the character's inventory is locked (starting items not done)."""
        return not starting_items_done(obj)

    @admin.action(description="Mark starting items done")
    def mark_starting_items_done_action(self, request, queryset):
        """Admin action to mark starting items done for selected characters."""
        success_count = 0
        for character in queryset:
            if not is_club_admin(request.user, character.club):
                self.message_user(
                    request,
                    f"{character.name}: You must be a club admin to mark starting items done.",
                    messages.ERROR,
                )
                continue
            try:
                mark_starting_items_done(character, by=request.user)
            except PermissionDenied:
                self.message_user(
                    request,
                    f"{character.name}: You must be a club admin to mark starting items done.",
                    messages.ERROR,
                )
                continue
            except StartingItemsMarkError as exc:
                self.message_user(
                    request,
                    f"{character.name}: {exc}",
                    messages.WARNING,
                )
                continue
            except Exception as exc:
                self.message_user(
                    request,
                    f"{character.name}: {exc}",
                    messages.ERROR,
                )
                continue
            success_count += 1
        if success_count:
            self.message_user(
                request,
                f"Marked starting items done for {success_count} character(s).",
                messages.SUCCESS,
            )

    @admin.action(description="Undo starting items mark")
    def undo_starting_items_mark_action(self, request, queryset):
        """Admin action to undo starting items mark for selected characters."""
        success_count = 0
        for character in queryset:
            if not is_club_admin(request.user, character.club):
                self.message_user(
                    request,
                    f"{character.name}: You must be a club admin to undo starting items mark.",
                    messages.ERROR,
                )
                continue
            try:
                undo_starting_items_done(character, by=request.user)
            except PermissionDenied:
                self.message_user(
                    request,
                    f"{character.name}: You must be a club admin to undo starting items mark.",
                    messages.ERROR,
                )
                continue
            except StartingItemsMarkError as exc:
                self.message_user(
                    request,
                    f"{character.name}: {exc}",
                    messages.WARNING,
                )
                continue
            except Exception as exc:
                self.message_user(
                    request,
                    f"{character.name}: {exc}",
                    messages.ERROR,
                )
                continue
            success_count += 1
        if success_count:
            self.message_user(
                request,
                f"Undid starting items mark for {success_count} character(s).",
                messages.SUCCESS,
            )


@admin.register(CharacterStatusChange)
class CharacterStatusChangeAdmin(admin.ModelAdmin):
    row_club = club_column("character__club")
    list_display = ["character", "kind", "by", "at", "date", "row_club"]
    list_filter = ["kind", "at", "character__club"]
    search_fields = ["character__name", "by__user__display_name"]
    list_select_related = ["character__club"]
    readonly_fields = ["character", "kind", "by", "at", "note", "date", "row_club"]
    date_hierarchy = "at"
    ordering = ["-at"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(SelectedCharacter)
class SelectedCharacterAdmin(admin.ModelAdmin):
    row_club = club_column("membership__club")
    list_display = ["membership", "character", "row_club"]
    list_filter = ["membership__club"]
    search_fields = ["membership__user__email", "membership__user__display_name", "character__name"]
    readonly_fields = ["row_club"]
    date_hierarchy = "membership__created"
    ordering = ["membership__user__display_name"]
    autocomplete_fields = ["membership", "character"]


@admin.register(JunkMark)
class JunkMarkAdmin(admin.ModelAdmin):
    row_club = club_column("character__club")
    list_display = ["character", "item", "quantity", "row_club"]
    list_filter = ["character__club"]
    search_fields = ["character__name", "item__name"]
    readonly_fields = ["row_club"]
    ordering = ["character__name", "item__name"]
    autocomplete_fields = ["character", "item"]


@admin.register(ItemNote)
class ItemNoteAdmin(admin.ModelAdmin):
    row_club = club_column("character__club")
    list_display = ["character", "item", "truncated_text", "row_club"]
    list_filter = ["character__club"]
    search_fields = ["character__name", "item__name", "text"]
    ordering = ["character__name", "item__name"]
    autocomplete_fields = ["character", "item"]
    readonly_fields = ["text", "row_club"]

    @admin.display(description="Text")
    def truncated_text(self, obj):
        """Return truncated text for list display."""
        if len(obj.text) > 50:
            return obj.text[:47] + "..."
        return obj.text


@admin.register(FavoriteItem)
class FavoriteItemAdmin(admin.ModelAdmin):
    row_club = club_column("character__club")
    list_display = ["character", "item", "created_at", "row_club"]
    list_filter = ["character__club"]
    search_fields = ["character__name", "item__name"]
    ordering = ["character__name", "item__name"]
    autocomplete_fields = ["character", "item"]
    readonly_fields = ["created_at", "row_club"]

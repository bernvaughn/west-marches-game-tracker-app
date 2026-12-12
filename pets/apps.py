"""Pets app configuration: side-menu entries and sheet section registration."""

from django.apps import AppConfig

from accounts import navigation
from accounts.apps import is_gm_or_admin, is_member
from player_characters.sheet_sections import register_sheet_section


class PetsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "pets"
    verbose_name = "Pets"

    def ready(self):
        from pets.sheet import sheet_context

        reg = navigation.register
        # Character group: the player's active pet corral.
        reg("character", "Corral", "pets:corral", is_member, 55, icon="bullseye")
        # Club group: shared view of all pets, then GM-only management.
        reg("club", "Pets", "pets:shared", is_member, 55, icon="people")
        reg("club", "Manage pets", "pets:manage", is_gm_or_admin, 60, icon="gear")

        # Sheet section: stub context returns None, so nothing renders until P7.
        register_sheet_section(
            key="pets",
            order=70,
            template="pets/_sheet_panel.html",
            context_fn=sheet_context,
            feature="pets",
        )

from django.apps import AppConfig


class CharacterBuildConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "character_build"
    verbose_name = "Character build"

    def ready(self):
        from player_characters.classes import register_level_hook
        from player_characters.sheet_sections import register_sheet_section

        from . import hp_levels, hp_total, numbers, panel_hp, panel_numbers

        numbers.register_base("max_hp", hp_total.base, kind=numbers.HAND)
        register_level_hook(hp_levels.on_level_change)
        register_sheet_section("hit_points", 22, "character_build/_panel_hp.html", panel_hp.context)

        register_sheet_section(
            "numbers", 20, "character_build/_panel_numbers.html", panel_numbers.context
        )

        from accounts.apps import is_gm_or_admin
        from accounts.navigation import register

        register(
            "character",
            "Try a build",
            "character_build:preview",
            is_gm_or_admin,
            62,
            icon="person-gear",
        )

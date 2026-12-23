from django.apps import AppConfig


class SpellsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "spells"
    verbose_name = "Spells"

    def ready(self):
        from . import numbers_spells

        numbers_spells.register()

        from player_characters.classes import register_level_hook

        from . import swaps

        register_level_hook(swaps.on_level_change)

        from player_characters.sheet_sections import register_sheet_section

        from . import panel_spells

        register_sheet_section("spells", 23, "spells/_panel_spells.html", panel_spells.context)

        from accounts import navigation

        navigation.register(
            "character",
            "Spells",
            "spells:list",
            None,
            35,
            icon="stars",
            also_current=("spells:detail",),
        )

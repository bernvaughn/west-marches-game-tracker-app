from django.apps import AppConfig


class CharacterBuildConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "character_build"
    verbose_name = "Character build"

    def ready(self):
        from player_characters.sheet_sections import register_sheet_section

        from . import panel_numbers

        register_sheet_section(
            "numbers", 20, "character_build/_panel_numbers.html", panel_numbers.context
        )

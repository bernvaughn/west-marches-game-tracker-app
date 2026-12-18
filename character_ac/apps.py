from django.apps import AppConfig


class CharacterAcConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "character_ac"
    verbose_name = "Character AC"

    def ready(self):
        from character_build import numbers
        from player_characters.sheet_sections import register_sheet_section

        from . import ac, panel_ac

        numbers.register_base("ac", ac.base, kind=numbers.HAND)
        numbers.register_worn(ac.worn_loader)
        register_sheet_section("armor_class", 21, "character_ac/_panel_ac.html", panel_ac.context)

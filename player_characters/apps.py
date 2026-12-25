from django.apps import AppConfig


class PlayerCharactersConfig(AppConfig):
    name = "player_characters"

    def ready(self):
        from accounts import navigation
        from accounts.apps import is_gm_or_admin
        from accounts.permissions import _membership

        reg = navigation.register
        reg(
            "character",
            "My character",
            "characters:mine",
            None,
            10,
            icon="person",
            shortcut_order=10,
            also_current=(
                "characters:detail",
                "characters:edit",
                "characters:classes",
                "characters:handover",
                "characters:adjust",
                "characters:consume",
                "characters:transfer",
                "characters:print_items",
                "characters:print_session_pack",
                "character_build:abilities",
                "character_build:abilities_history",
                "character_build:choices",
                "character_build:choices_history",
                "character_build:choices_deck",
                "character_build:choices_card",
                "character_build:choices_pick",
                "character_build:choices_done",
                "character_build:hit_points",
                "character_build:hit_points_history",
                "ledger:character_history",
                "spells:choose",
                "spells:history",
                "play_tracker:list",
                "play_tracker:play_copy",
                "play_tracker:table_sheet",
                "achievements_year:detail",
                "achievements:give",
            ),
            shortcut_label="Character",
        )
        reg("character", "Character directory", "characters:directory", None, 15, icon="people")
        reg("character", "All characters", "characters:index", is_gm_or_admin, 60, icon="people")
        reg(
            "downtime",
            "Award Loot to Party",
            "characters:bulk_award",
            is_gm_or_admin,
            90,
            icon="cash-stack",
        )
        reg("character", "New character", "characters:create", None, 20, icon="person-plus")
        reg("character", "Character slips", "characters:slips", None, 30, icon="file-earmark-text")
        reg(
            "character",
            "Archived characters",
            "characters:archived",
            lambda r: _membership(r.user, r.club) is not None,
            40,
            icon="archive",
        )
        reg(
            "character",
            "The Fallen",
            "characters:fallen",
            lambda r: _membership(r.user, r.club) is not None,
            50,
            icon="flower1",
        )
        reg(
            "character",
            "Character stats",
            "characters:stats",
            lambda r: _membership(r.user, r.club) is not None,
            16,
            icon="bar-chart",
            shortcut_order=60,
            shortcut_label="Stats",
        )

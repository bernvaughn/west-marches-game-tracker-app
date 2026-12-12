from django.apps import AppConfig


class QuestsConfig(AppConfig):
    name = "quests"

    def ready(self):
        from accounts import navigation
        from accounts.apps import is_admin

        reg = navigation.register
        reg("quests", "Quests", "quests:index", None, 10, icon="journal-text", shortcut_order=30)
        reg("quests", "Manage quests", "quests:manage", is_admin, 20, icon="journal-check")

        # Pay held quest downtime points when downtime is switched back on.
        from accounts.features import feature_toggled

        from .services import pay_held_quest_points

        def _on_feature_toggled(sender, club, key, enabled, **kwargs):
            if key == "downtime" and enabled:
                pay_held_quest_points(club)

        feature_toggled.connect(_on_feature_toggled, dispatch_uid="quests.pay_held_downtime")

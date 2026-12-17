from django.apps import AppConfig


class MapConfig(AppConfig):
    name = "map"

    def ready(self):
        from accounts import approvals

        from . import signals  # noqa: F401
        from .approvals import open_map_requests

        approvals.register(open_map_requests, feature="map")

        from accounts import navigation
        from accounts.apps import is_gm_or_admin

        reg = navigation.register
        reg(
            "map",
            "All maps",
            "map:index",
            None,
            10,
            icon="map",
        )
        reg("map", "XP table", "map:xp", None, 120, icon="table")
        reg("map", "Map requests", "map:requests", None, 70, icon="pin-map")
        reg("map", "New map", "map:map_create", is_gm_or_admin, 80, icon="plus-square")

        from accounts import review_inbox

        from .hooks_inbox import SOURCE

        review_inbox.register(SOURCE)

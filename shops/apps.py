from django.apps import AppConfig


class ShopsConfig(AppConfig):
    name = "shops"

    def ready(self):
        from accounts import navigation
        from accounts.apps import is_admin

        reg = navigation.register
        reg(
            "items",
            "Town",
            "shops:index",
            None,
            20,
            icon="buildings",
            shortcut_order=20,
            also_current=(
                "shops:detail",
                "shops:player_shop",
                "shops:sell_junk_pick",
            ),
        )
        reg("items", "Manage shops", "shops:manage_list", is_admin, 50, icon="shop-window")
        reg("items", "Rotations", "shops:rotation_list", is_admin, 52, icon="arrow-repeat")

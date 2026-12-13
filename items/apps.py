from django.apps import AppConfig


class ItemsConfig(AppConfig):
    name = "items"

    def ready(self):
        from accounts import navigation
        from accounts.apps import is_admin

        reg = navigation.register
        reg("items", "Items", "items:index", None, 10, icon="box-seam")
        reg("items", "Item tags", "items:tags", is_admin, 55, icon="tags")
        reg("items", "Enchantments", "items:enchantments", is_admin, 56, icon="magic")

        # Signal receivers that keep generated items in step with their parts.
        import items.signals  # noqa: F401

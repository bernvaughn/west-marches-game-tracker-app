"""Form widgets for the shared item picker component."""

from django import forms
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.safestring import mark_safe

from items.values import format_item_value


def _pk_url_template(reverse_name, club):
    """Reverse a URL that takes an enchantment pk and swap the pk for ``__PK__``.

    The picker JS replaces ``__PK__`` with the selected enchantment's pk, so the
    widget only ever hands out club-scoped URLs.
    """
    url = reverse(reverse_name, args=[club.slug, 0])
    return url.replace("/0/", "/__PK__/", 1)


class ItemPickerWidget(forms.Widget):
    """
    Widget for picking a single item.

    Renders a search box, result list, and hidden input for the selected item ID.
    Falls back to a plain <select> when JavaScript is disabled.

    With ``allow_enchanted=True`` (and a ``club``) the picker also renders an
    "Enchanted item" button that opens a small flow: pick an enchantment, an
    eligible base, then the choice when the enchantment has one. The result is
    an ordinary item pk filled into the same hidden input. ``enchanted_rarity``
    and ``enchanted_starting_only`` limit which enchantments are offered.
    """

    template_name = "components/item_picker.html"

    def __init__(
        self,
        club=None,
        multi=False,
        attrs=None,
        allow_enchanted=False,
        enchanted_rarity=None,
        enchanted_starting_only=False,
    ):
        super().__init__(attrs)
        self.club = club
        self.multi = multi
        self.allow_enchanted = allow_enchanted
        self.enchanted_rarity = enchanted_rarity or ""
        self.enchanted_starting_only = enchanted_starting_only

    def get_context(self, name, value, attrs):
        context = super().get_context(name, value, attrs)
        context["widget"]["club"] = self.club
        context["widget"]["multi"] = self.multi
        context["widget"]["selected_items"] = self._selected_items(value)
        # The enchanted flow needs a club for its URLs; without one it stays off.
        allow_enchanted = bool(self.allow_enchanted and self.club)
        context["widget"]["allow_enchanted"] = allow_enchanted
        if self.club:
            context["widget"]["search_url"] = reverse("items:picker_search", args=[self.club.slug])
            # For no-JS fallback: items excluding retired, unless the current value is retired
            current_pks = [str(item["pk"]) for item in context["widget"]["selected_items"]]
            qs = self.club.items.filter(retired=False)
            if current_pks:
                qs = qs | self.club.items.filter(pk__in=current_pks)
            context["widget"]["fallback_items"] = qs.order_by("name")
            if allow_enchanted:
                context["widget"]["enchantments_url"] = reverse(
                    "items:picker_enchantments", args=[self.club.slug]
                )
                context["widget"]["enchantment_bases_url"] = _pk_url_template(
                    "items:picker_enchantment_bases", self.club
                )
                context["widget"]["enchantment_resolve_url"] = _pk_url_template(
                    "items:picker_enchantment_resolve", self.club
                )
                context["widget"]["enchanted_rarity"] = self.enchanted_rarity
                context["widget"]["enchanted_starting_only"] = self.enchanted_starting_only
        else:
            context["widget"]["search_url"] = ""
            context["widget"]["fallback_items"] = []
        # Ensure value is string for template comparison in no-JS fallback
        context["widget"]["value"] = str(value) if value not in (None, "") else ""
        return context

    @staticmethod
    def _parse_value(value):
        """Return the selected item pks held by `value`.

        Accepts an int, a str (a pk or comma-separated pks), a list or tuple of
        pks, or a model instance. Anything else yields an empty list, never an
        error.
        """
        if value is None or value == "" or isinstance(value, bool):
            return []
        if isinstance(value, int):
            return [value]
        if hasattr(value, "pk"):
            return [value.pk] if value.pk is not None else []
        if isinstance(value, (list, tuple)):
            parts = [str(part) for part in value]
        else:
            parts = [part for part in str(value).replace(" ", "").split(",") if part]
        pks = []
        for part in parts:
            try:
                pks.append(int(part))
            except (TypeError, ValueError):
                continue
        return pks

    def _selected_items(self, value):
        """Resolve the currently selected item(s) for the selected state."""
        if not self.club:
            return []
        pks = self._parse_value(value)
        if not pks:
            return []
        items = self.club.items.filter(pk__in=pks)
        item_map = {item.pk: item for item in items}
        selected = []
        for pk in pks:
            item = item_map.get(pk)
            if item is not None:
                selected.append(
                    {
                        "pk": item.pk,
                        "name": item.name,
                        "symbol": item.symbol,
                        "value": format_item_value(item),
                    }
                )
        return selected

    def render(self, name, value, attrs=None, renderer=None):
        context = self.get_context(name, value, attrs)
        return mark_safe(render_to_string(self.template_name, context))

    def value_from_datadict(self, data, files, name):
        return data.get(name)


class ItemMultiPickerWidget(ItemPickerWidget):
    """
    Widget for picking multiple items.

    Renders a search box, result list, and hidden input for comma-separated item IDs.
    Accepts the same ``allow_enchanted`` / ``enchanted_rarity`` /
    ``enchanted_starting_only`` options as :class:`ItemPickerWidget`.
    """

    def __init__(
        self,
        club=None,
        attrs=None,
        allow_enchanted=False,
        enchanted_rarity=None,
        enchanted_starting_only=False,
    ):
        super().__init__(
            club=club,
            multi=True,
            attrs=attrs,
            allow_enchanted=allow_enchanted,
            enchanted_rarity=enchanted_rarity,
            enchanted_starting_only=enchanted_starting_only,
        )

    def value_from_datadict(self, data, files, name):
        value = data.get(name, "")
        if not value:
            return []
        return [int(v) for v in value.split(",") if v.isdigit()]

    def format_value(self, value):
        if not value:
            return ""
        if isinstance(value, (list, tuple)):
            return ",".join(str(v) for v in value)
        return str(value)

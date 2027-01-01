"""Static bundle definitions and builder for the static files system."""

import posixpath
import re

from django.core.files.base import ContentFile

# Constants for the bundle file names
CSS_BUNDLE = "bundles/site.css"
JS_BUNDLE = "bundles/site.js"


# Global CSS files in the order they appear in base.html (excluding vendor bootstrap)
GLOBAL_CSS = (
    ("css/tokens.css", ""),
    ("css/nav_roles.css", ""),
    ("css/components.css", ""),
    ("css/bottom_bar.css", ""),
    ("css/coins.css", ""),
    ("css/areas/accounts.css", ""),
    ("css/areas/quests.css", ""),
    ("css/areas/characters.css", ""),
    ("css/areas/setup.css", ""),
    ("css/areas/build_skills.css", ""),
    ("css/areas/build_features.css", ""),
    ("css/areas/build_choices.css", ""),
    ("css/areas/choice_cards.css", ""),
    ("css/areas/build_history.css", ""),
    ("css/areas/catalogue.css", ""),
    ("css/areas/agent.css", ""),
    ("css/areas/shops.css", ""),
    ("css/areas/goals.css", ""),
    ("css/areas/town_scene.css", ""),
    ("css/areas/memorial.css", ""),
    ("css/areas/containers.css", ""),
    ("css/areas/downtime.css", ""),
    ("css/areas/play-copy.css", ""),
    ("css/sessions.css", ""),
    ("css/item_picker.css", ""),
    ("css/print.css", "print"),
)


# Styles that only some areas need. An area file loads after the shared file.
AREA_CSS = {
    "shops": (
        ("css/areas/shops.css", ""),
        ("css/areas/town_scene.css", ""),
        ("css/areas/memorial.css", ""),
    ),
    "agent": (("css/areas/agent.css", ""),),
    "character_build": (
        ("css/areas/build_choices.css", ""),
        ("css/areas/build_history.css", ""),
    ),
    "play_tracker": (("css/areas/play-copy.css", ""),),
}

# URL namespace to the area whose styles that page needs.
AREA_BY_NAMESPACE = {
    "shops": "shops",
    "agent_access": "agent",
    "oauth2_provider": "agent",
    "character_build": "character_build",
    "play_tracker": "play_tracker",
}

# The memorial style is in the shared file too: the where-to-buy modal includes it inline.
SHARED_AND_AREA = frozenset({"css/areas/memorial.css"})

_AREA_ONLY = {
    path for parts in AREA_CSS.values() for path, _ in parts if path not in SHARED_AND_AREA
}

# The shared file: every global style that is not only for one area, in cascade order.
SHARED_CSS = tuple(item for item in GLOBAL_CSS if item[0] not in _AREA_ONLY)


def area_css_bundle(area):
    """Name of the combined style file for one area."""
    return f"bundles/area-{area}.css"


# Global JS files in the order they appear in base.html (excluding vendor bootstrap and htmx)
GLOBAL_JS = (
    ("js/modal.js", ""),
    ("pets/corral.js", ""),
    ("js/print_frame.js", ""),
    ("js/tooltips.js", ""),
    ("js/explain.js", ""),
    ("js/toast.js", ""),
    ("js/shortcuts.js", ""),
    ("js/menu_search.js", ""),
    ("js/container_open.js", ""),
    ("js/print_page.js", ""),
    ("js/clipboard.js", ""),
    ("js/item_picker.js", ""),
    ("js/htmx_errors.js", ""),
    ("js/submit_once.js", ""),
    ("js/form_error_focus.js", ""),
    ("js/local_time.js", ""),
    ("js/command_palette.js", ""),
    ("js/qty_stepper.js", ""),
    ("js/tabs.js", ""),
    ("js/in_place.js", ""),
    ("js/phone_fold.js", ""),
    ("js/password_rules.js", ""),
)

# Scripts that only some pages need. An area file loads after the shared file.
AREA_JS = {
    "picker": (("js/item_picker.js", ""),),
    "sheet": (("js/container_open.js", ""),),
    "pets": (("pets/corral.js", ""),),
}

# Key: a URL namespace, or a full view name "namespace:name". Value: area names in load order.
JS_AREAS = {
    "characters": ("picker", "sheet"),
    "items": ("picker",),
    "quests": ("picker",),
    "downtime": ("picker",),
    "ledger": ("picker",),
    "goals": ("picker",),
    "rewards": ("picker",),
    "starting_equipment": ("picker",),
    "player_items": ("picker",),
    "play_sessions": ("picker",),
    "agent_access": ("picker",),
    "accounts:message_inbox": ("picker",),
    "accounts:message_give_items": ("picker",),
    "shops:stock_add": ("picker",),
    "shops:buy_entry_add": ("picker",),
    "pets": ("pets",),
}

_JS_AREA_ONLY = {path for parts in AREA_JS.values() for path, _ in parts}

# The shared file: every global script that is not only for one area, in load order.
SHARED_JS = tuple(item for item in GLOBAL_JS if item[0] not in _JS_AREA_ONLY)


def area_js_bundle(area):
    """Name of the combined script file for one area."""
    return f"bundles/area-{area}.js"


_URL_RE = re.compile(r"url\(\s*(['\"]?)([^'\")]+)\1\s*\)")


def _read(storage, name):
    with storage.open(name) as handle:
        return handle.read().decode("utf-8")


def _rewrite_urls(css, part):
    """Make relative url(...) values resolve from the bundle folder."""
    part_dir = posixpath.dirname(part)
    bundle_dir = posixpath.dirname(CSS_BUNDLE)

    def replace(match):
        quote, value = match.group(1), match.group(2).strip()
        if value.startswith(("/", "#", "data:")) or "://" in value:
            return match.group(0)
        target = posixpath.normpath(posixpath.join(part_dir, value))
        return f"url({quote}{posixpath.relpath(target, bundle_dir)}{quote})"

    return _URL_RE.sub(replace, css)


def _write(storage, name, text):
    if storage.exists(name):
        storage.delete(name)
    saved = storage.save(name, ContentFile(text.encode("utf-8")))
    if saved != name:
        raise RuntimeError(f"Bundle saved as {saved}, expected {name}")


def _js_text(storage, parts):
    return "".join(f"/* {path} */\n{_read(storage, path)}\n;\n" for path, _ in parts)


def _css_text(storage, parts):
    css = []
    for path, media in parts:
        text = _rewrite_urls(_read(storage, path), path)
        if media == "print":
            text = f"@media print {{\n{text}\n}}"
        css.append(f"/* {path} */\n{text}\n")
    return "".join(css)


def build_bundles(storage):
    """Join the CSS and JS parts into bundle files. Return the names written."""
    written = {CSS_BUNDLE: _css_text(storage, SHARED_CSS)}
    for area, parts in AREA_CSS.items():
        written[area_css_bundle(area)] = _css_text(storage, parts)
    written[JS_BUNDLE] = _js_text(storage, SHARED_JS)
    for area, parts in AREA_JS.items():
        written[area_js_bundle(area)] = _js_text(storage, parts)
    for name, text in written.items():
        _write(storage, name, text)
    return list(written)

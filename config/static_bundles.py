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


# Global JS files in the order they appear in base.html (excluding vendor bootstrap and htmx)
GLOBAL_JS = (
    ("js/modal.js", ""),
    ("pets/corral.js", ""),
    ("js/print_frame.js", ""),
    ("js/tooltips.js", ""),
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
)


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


def build_bundles(storage):
    """Join the global CSS and JS parts into two files. Return the names written."""
    css = []
    for path, media in GLOBAL_CSS:
        text = _rewrite_urls(_read(storage, path), path)
        if media == "print":
            text = f"@media print {{\n{text}\n}}"
        css.append(f"/* {path} */\n{text}\n")
    js = [f"/* {path} */\n{_read(storage, path)}\n;\n" for path, _ in GLOBAL_JS]
    _write(storage, CSS_BUNDLE, "".join(css))
    _write(storage, JS_BUNDLE, "".join(js))
    return [CSS_BUNDLE, JS_BUNDLE]

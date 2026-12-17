"""Static bundle definitions and builder for the static files system."""

import os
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
    ("css/coins.css", ""),
    ("css/areas/accounts.css", ""),
    ("css/areas/quests.css", ""),
    ("css/areas/characters.css", ""),
    ("css/areas/build_skills.css", ""),
    ("css/areas/build_features.css", ""),
    ("css/areas/build_choices.css", ""),
    ("css/areas/build_history.css", ""),
    ("css/areas/catalogue.css", ""),
    ("css/areas/agent.css", ""),
    ("css/areas/shops.css", ""),
    ("css/areas/goals.css", ""),
    ("css/areas/town_scene.css", ""),
    ("css/areas/memorial.css", ""),
    ("css/areas/containers.css", ""),
    ("css/areas/downtime.css", ""),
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
    ("js/command_palette.js", ""),
)


def build_bundles(storage):
    """
    Build the CSS and JS bundles.

    This function:
    - Deletes any existing bundle files.
    - Processes each CSS file:
        - Wraps print-media parts in @media print { … } if needed.
        - Prepends a comment indicating the file path.
        - Rewrites all url(...) expressions to be relative to the bundle location.
    - Processes each JS file:
        - Prepends a comment indicating the file path.
        - Appends a semicolon and newline at the end.
    - Concatenates all CSS parts into the CSS bundle.
    - Concatenates all JS parts into the JS bundle.
    - Saves the modified source files and the new bundle files.
    - Returns a list of the bundle names that were created.
    """
    # Delete existing bundles if they exist
    if storage.exists(CSS_BUNDLE):
        storage.delete(CSS_BUNDLE)
    if storage.exists(JS_BUNDLE):
        storage.delete(JS_BUNDLE)

    # Process CSS files
    for path, media in GLOBAL_CSS:
        # Read the file
        file_handle = storage.open(path)
        content = file_handle.read()
        file_handle.close()
        # Ensure content is a string
        if isinstance(content, bytes):
            content = content.decode("utf-8")

        # Wrap print media parts if needed
        if media == "print":
            content = f"@media print {{\n{content}\n}}"

        # Prepend comment indicating the file path
        content = f"/* {path} */\n" + content

        # Rewrite URLs inside the file
        def replace_url(match):
            quote = match.group(1)
            value = match.group(2).strip()
            # Skip URLs that are absolute, CDN, data, or external
            if (
                value.startswith("/")
                or value.startswith("#")
                or value.startswith("data:")
                or "://" in value
            ):
                return match.group(0)
            # Resolve relative to the part's directory (the CSS file's directory)
            part_dir = os.path.dirname(path)
            resolved = posixpath.normpath(os.path.join(part_dir, value))
            # Compute relative path from the bundle directory (bundles/)
            bundle_dir = os.path.dirname(CSS_BUNDLE)  # "bundles"
            target = posixpath.relpath(resolved, bundle_dir)
            return f"url({quote}{target}{quote})"

        url_pattern = r"url\(\s*(['\"]?)([^'\"\"\\s]+)\1\s*\)"
        content = re.sub(url_pattern, replace_url, content)

        # Save the modified file back
        storage.save(path, ContentFile(content.encode("utf-8")))

    # Process JS files
    for path, _ in GLOBAL_JS:
        file_handle = storage.open(path)
        content = file_handle.read()
        file_handle.close()
        # Ensure content is a string
        if isinstance(content, bytes):
            content = content.decode("utf-8")

        # Prepend comment indicating the file path
        content = f"/* {path} */\n" + content

        # Append semicolon and newline at the end
        if not content.endswith(";\n"):
            content += ";\n"

        storage.save(path, ContentFile(content.encode("utf-8")))

    # Create the CSS bundle by concatenating all CSS parts in order
    css_parts = []
    for path, _ in GLOBAL_CSS:
        file_handle = storage.open(path)
        content = file_handle.read()
        file_handle.close()
        if isinstance(content, bytes):
            content = content.decode("utf-8")
        css_parts.append(content)
    css_bundle_content = "".join(css_parts)
    storage.save(CSS_BUNDLE, ContentFile(css_bundle_content.encode("utf-8")))

    # Create the JS bundle by concatenating all JS parts in order
    js_parts = []
    for path, _ in GLOBAL_JS:
        file_handle = storage.open(path)
        content = file_handle.read()
        file_handle.close()
        if isinstance(content, bytes):
            content = content.decode("utf-8")
        js_parts.append(content)
    js_bundle_content = "".join(js_parts)
    storage.save(JS_BUNDLE, ContentFile(js_bundle_content.encode("utf-8")))

    return [CSS_BUNDLE, JS_BUNDLE]

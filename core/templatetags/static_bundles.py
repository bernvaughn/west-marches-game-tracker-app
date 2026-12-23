from django import template
from django.conf import settings
from django.contrib.staticfiles.storage import staticfiles_storage
from django.utils.html import format_html, format_html_join

from config.icon_sprite import ICON_SPRITE, VENDOR_SPRITE
from config.static_bundles import CSS_BUNDLE, GLOBAL_CSS, GLOBAL_JS, JS_BUNDLE

register = template.Library()


def _use_bundle(name):
    return not settings.DEBUG and staticfiles_storage.exists(name)


@register.simple_tag
def bundled_css():
    """Link the combined CSS file, or each global CSS file when no bundle is in use."""
    if _use_bundle(CSS_BUNDLE):
        return format_html('<link rel="stylesheet" href="{}">', staticfiles_storage.url(CSS_BUNDLE))
    return format_html_join(
        "\n  ",
        '<link rel="stylesheet" href="{}"{}>',
        (
            (staticfiles_storage.url(path), format_html(' media="{}"', media) if media else "")
            for path, media in GLOBAL_CSS
        ),
    )


@register.simple_tag
def bundled_js():
    """Link the combined JS file, or each global JS file when no bundle is in use."""
    if _use_bundle(JS_BUNDLE):
        return format_html('<script src="{}" defer></script>', staticfiles_storage.url(JS_BUNDLE))
    return format_html_join(
        "\n  ",
        '<script src="{}" defer></script>',
        ((staticfiles_storage.url(path),) for path, _ in GLOBAL_JS),
    )


@register.simple_tag
def icon_sprite_url():
    """URL of the small icon file, or of the full vendor file when no bundle is in use."""
    return staticfiles_storage.url(ICON_SPRITE if _use_bundle(ICON_SPRITE) else VENDOR_SPRITE)

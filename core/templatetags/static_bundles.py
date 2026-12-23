from django import template
from django.conf import settings
from django.contrib.staticfiles.storage import staticfiles_storage
from django.utils.html import format_html, format_html_join

from config.icon_sprite import ICON_SPRITE, VENDOR_SPRITE
from config.static_bundles import (
    AREA_BY_NAMESPACE,
    AREA_CSS,
    CSS_BUNDLE,
    GLOBAL_JS,
    JS_BUNDLE,
    SHARED_CSS,
    area_css_bundle,
)

register = template.Library()


def _use_bundle(name):
    return not settings.DEBUG and staticfiles_storage.exists(name)


def _area(context):
    request = context.get("request")
    match = getattr(request, "resolver_match", None)
    return AREA_BY_NAMESPACE.get(match.namespace) if match else None


def _link(href, media=""):
    return format_html(
        '<link rel="stylesheet" href="{}"{}>',
        href,
        format_html(' media="{}"', media) if media else "",
    )


@register.simple_tag(takes_context=True)
def bundled_css(context):
    """Link the shared CSS file and the file of the page's area.

    With no bundle in use, link each source file of the same set.
    """
    area = _area(context)
    if _use_bundle(CSS_BUNDLE):
        links = [_link(staticfiles_storage.url(CSS_BUNDLE))]
        if area and staticfiles_storage.exists(area_css_bundle(area)):
            links.append(_link(staticfiles_storage.url(area_css_bundle(area))))
    else:
        parts = SHARED_CSS + (AREA_CSS[area] if area else ())
        links = [_link(staticfiles_storage.url(path), media) for path, media in parts]
    return format_html_join("\n  ", "{}", ((link,) for link in links))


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

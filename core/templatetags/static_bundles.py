from django import template
from django.conf import settings
from django.contrib.staticfiles.storage import staticfiles_storage
from django.utils.html import format_html, format_html_join

from config.icon_sprite import ICON_SPRITE, VENDOR_SPRITE
from config.static_bundles import (
    AREA_BY_NAMESPACE,
    AREA_CSS,
    AREA_JS,
    CSS_BUNDLE,
    JS_AREAS,
    JS_BUNDLE,
    SHARED_CSS,
    SHARED_JS,
    area_css_bundle,
    area_js_bundle,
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


def _js_areas(context):
    """Script areas for the page: its view name first, then its namespace."""
    match = getattr(context.get("request"), "resolver_match", None)
    if not match:
        return ()
    return JS_AREAS.get(match.view_name) or JS_AREAS.get(match.namespace) or ()


@register.simple_tag(takes_context=True)
def bundled_js(context):
    """Link the shared script file and the files of the page's script areas.

    With no bundle in use, link each source file of the same set.
    """
    areas = _js_areas(context)
    if _use_bundle(JS_BUNDLE):
        hrefs = [staticfiles_storage.url(JS_BUNDLE)]
        hrefs += [
            staticfiles_storage.url(area_js_bundle(a))
            for a in areas
            if staticfiles_storage.exists(area_js_bundle(a))
        ]
    else:
        parts = SHARED_JS + tuple(item for a in areas for item in AREA_JS[a])
        hrefs = [staticfiles_storage.url(path) for path, _ in parts]
    return format_html_join("\n  ", '<script src="{}" defer></script>', ((h,) for h in hrefs))


@register.simple_tag
def icon_sprite_url():
    """URL of the small icon file, or of the full vendor file when no bundle is in use."""
    return staticfiles_storage.url(ICON_SPRITE if _use_bundle(ICON_SPRITE) else VENDOR_SPRITE)

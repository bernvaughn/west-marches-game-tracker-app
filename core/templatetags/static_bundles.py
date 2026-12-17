from django import template
from django.conf import settings
from django.contrib.staticfiles.storage import staticfiles_storage
from django.utils.html import format_html, format_html_join

from config.static_bundles import CSS_BUNDLE, JS_BUNDLE, GLOBAL_CSS, GLOBAL_JS

register = template.Library()

@register.simple_tag
def _use_bundle(name):
    """Check if a bundle exists and DEBUG is off."""
    return not settings.DEBUG and staticfiles_storage.exists(name)

@register.simple_tag
def bundled_css():
    """Render the bundled CSS link or fallback links."""
    storage = staticfiles_storage
    if settings.DEBUG or not storage.exists(CSS_BUNDLE):
        # Fallback: list each CSS file
        links = []
        for path, media in GLOBAL_CSS:
            if media:
                links.append(f'<link rel="stylesheet" href="{storage.url(path)}" media="{media}">')
            else:
                links.append(f'<link rel="stylesheet" href="{storage.url(path)}">')
        return format_html_join('', links)
    else:
        return format_html('<link rel="stylesheet" href="{}" />'.format(storage.url(CSS_BUNDLE)))

@register.simple_tag
def bundled_js():
    """Render the bundled JS script tag or fallback links."""
    storage = staticfiles_storage
    if settings.DEBUG or not storage.exists(JS_BUNDLE):
        scripts = []
        for path, _ in GLOBAL_JS:
            scripts.append(f'<script src="{storage.url(path)}" defer></script>')
        return format_html_join('', scripts)
    else:
        return format_html('<script src="{}" defer></script>'.format(storage.url(JS_BUNDLE)))
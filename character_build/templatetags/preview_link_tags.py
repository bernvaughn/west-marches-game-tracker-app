"""Template tag that gives the Try a build URL for an option row."""

from django import template

from character_build.preview_links import PreviewLinks

register = template.Library()


@register.simple_tag(takes_context=True)
def preview_option_url(context, club, obj, source=None):
    links = context.render_context.setdefault("preview_links", PreviewLinks(club))
    return links.url(obj, source)

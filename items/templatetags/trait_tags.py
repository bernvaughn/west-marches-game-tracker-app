"""Template tag that shows item traits as colored pills (U322)."""

from django import template

from items.traits import default_color, parse_traits

register = template.Library()


@register.inclusion_tag("components/trait_pills.html", takes_context=True)
def trait_pills(context, value, limit=None):
    """Render ``value`` as one pill per trait; ``limit`` adds "+N more" text."""

    names = parse_traits(value)
    more = 0
    if isinstance(limit, int) and limit > 0 and len(names) > limit:
        more = len(names) - limit
        names = names[:limit]
    return {"traits": [{"name": n, "color": default_color(n)} for n in names], "more": more}

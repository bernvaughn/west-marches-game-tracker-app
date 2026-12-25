import json

from django import template
from django.utils.safestring import mark_safe

from ..features import FEATURE_KEYS
from ..names import person_label as _person_label
from ..permissions import (
    _membership,
    can_reset_password,
    can_see_email,
    can_see_gm_details,
    password_reset_mode,
)
from ..permissions import (
    can_view_inventory as _can_view_inventory,
)
from ..permissions import (
    is_club_admin as _is_club_admin,
)
from ..permissions import (
    is_game_master as _is_game_master,
)

register = template.Library()


@register.simple_tag
def person_label(user, show_email=False):
    """The name to show for a person. The caller says whether the viewer may see emails."""
    return _person_label(user, bool(show_email))


_FLASH_KEY = "wm_flash_slot"
_FLASH_TEMPLATE = "components/messages.html"


@register.filter
def json_script_unescaped(value):
    """Return JSON-encoded value safe for use in a data attribute (no script tags).
    Django will HTML-escape the value for the attribute; the browser decodes it
    when reading via dataset API.
    """
    return json.dumps(value)


class FlashSlotNode(template.Node):
    """Wraps the page content in base.html. A page header shows the flash messages below itself.
    If none did, the messages go at the top of main."""

    def __init__(self, nodelist):
        self.nodelist = nodelist

    def render(self, context):
        slot = {"shown": False}
        with context.push(**{_FLASH_KEY: slot}):
            body = self.nodelist.render(context)
            if slot["shown"] or not context.get("messages"):
                return body
            slot["shown"] = True
            return context.template.engine.get_template(_FLASH_TEMPLATE).render(context) + body


@register.tag
def flash_slot(parser, token):
    nodelist = parser.parse(("endflash_slot",))
    parser.delete_first_token()
    return FlashSlotNode(nodelist)


@register.simple_tag(takes_context=True)
def flash_messages(context):
    """Render flash messages once, inside a flash_slot. Outside one, render nothing."""
    slot = context.get(_FLASH_KEY)
    if slot is None or slot["shown"] or not context.get("messages"):
        return ""
    slot["shown"] = True
    return mark_safe(context.template.engine.get_template(_FLASH_TEMPLATE).render(context))


@register.simple_tag(takes_context=True)
def member_email(context, user_obj):
    request = context["request"]
    if can_see_email(request.user, getattr(request, "club", None)):
        return user_obj.email
    return ""


@register.simple_tag(takes_context=True)
def can_see_gm_details_tag(context):
    request = context["request"]
    return can_see_gm_details(request.user, getattr(request, "club", None))


@register.filter
def can_reset(target, actor):
    return can_reset_password(actor, target)


@register.filter
def reset_mode(target, actor):
    return password_reset_mode(actor, target)


@register.simple_tag(takes_context=True)
def nav_entries(context):
    from .. import navigation

    return navigation.entries_for(context["request"])


@register.simple_tag(takes_context=True)
def keyboard_shortcuts(context):
    """Return the shortcuts that work on this page for this user."""
    from ..keyboard_shortcuts import shortcuts_for

    return shortcuts_for(context["request"])


@register.filter
def menu_sections(nav):
    """Non-empty Menu groups as (key, heading, icon, links), in display order (U60).

    A URL renders once per menu: the first section that contains it wins, so a
    link whose URL already appeared in an earlier section is dropped. A section
    left empty is not rendered.
    """
    from .. import navigation

    seen = set()
    sections = []
    for k, h, i in navigation.MENU_GROUPS:
        links = [link for link in nav.get(k, []) if not (link.url in seen or seen.add(link.url))]
        if links:
            sections.append((k, h, i, links))
    return sections


@register.filter
def nav_audiences(nav):
    """The set of link audiences present across the rendered menu sections.

    Used by _nav_key.html to derive the GM/Admin rows from the rendered links
    (and superuser), not from the group names.
    """
    audiences = set()
    for _k, _h, _i, links in menu_sections(nav):
        for link in links:
            audiences.add(link.audience)
    return audiences


@register.filter
def initials(value):
    """Up to two capital initials: 'Gwen the GM' -> 'GG', 'Alice' -> 'A'."""
    words = [w for w in str(value or "").replace("@", " ").split() if w]
    if not words:
        return "?"
    if len(words) == 1:
        return words[0][0].upper()
    return (words[0][0] + words[-1][0]).upper()


@register.simple_tag
def is_club_admin(user, club):
    """True if user is a club admin (or site admin) of club."""
    return _is_club_admin(user, club)


@register.simple_tag
def is_game_master(user, club):
    """True if user is a game master (or site admin) of club."""
    return _is_game_master(user, club)


@register.simple_tag
def is_club_member(user, club):
    """True if user is a member (or site admin) of club."""
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    return _membership(user, club) is not None


@register.filter
def can_view_inventory(user, character):
    """True if user can view the character's inventory (owner | GM | club admin | site admin)."""
    return _can_view_inventory(user, character)


class FeatureOnNode(template.Node):
    """Node for the {% feature_on %} block tag."""

    def __init__(self, feature_key, nodelist_true, nodelist_false):
        self.feature_key = feature_key
        self.nodelist_true = nodelist_true
        self.nodelist_false = nodelist_false

    def render(self, context):
        # Get club_features from context (set by context processor)
        club_features = context.get("club_features")
        if club_features is None:
            # Fallback: try to get from request.club
            request = context.get("request")
            if request is not None:
                club_features = getattr(request, "club_features", None)
            if club_features is None:
                # No club context - treat as all features enabled
                club_features = set(FEATURE_KEYS)

        # feature_key is a FilterExpression (from parser.compile_filter)
        # Both Variable and FilterExpression have a resolve() method
        feature_key = self.feature_key.resolve(context)

        if feature_key in club_features:
            return self.nodelist_true.render(context)
        else:
            return self.nodelist_false.render(context)


@register.tag(name="feature_on")
def do_feature_on(parser, token):
    """Block tag: {% feature_on "key" %}...{% else %}...{% endfeature_on %}"""
    bits = token.split_contents()
    if len(bits) != 2:
        raise template.TemplateSyntaxError(
            f"'{bits[0]!r}' tag takes exactly one argument (the feature key)"
        )
    feature_key = bits[1]
    # Parse as a variable so it can be a string literal or context variable
    feature_key_var = parser.compile_filter(feature_key)
    nodelist_true = parser.parse(("else", "endfeature_on"))
    token = parser.next_token()
    if token.contents == "else":
        nodelist_false = parser.parse(("endfeature_on",))
        parser.delete_first_token()
    else:
        nodelist_false = template.NodeList()
    return FeatureOnNode(feature_key_var, nodelist_true, nodelist_false)

"""Template tags that hook the build panels into the character sheet."""

from django import template
from django.template.loader import render_to_string

from character_build import panel_choices, panel_features, panel_skills

register = template.Library()


def _render(context, module, template_name, character):
    request = context.get("request")
    ctx = module.context(request, character)
    if ctx is None:
        return ""
    return render_to_string(template_name, ctx, request=request)


@register.simple_tag(takes_context=True)
def build_choices_notice(context, character):
    return _render(context, panel_choices, "character_build/_panel_choices.html", character)


@register.simple_tag(takes_context=True)
def build_skills_panel(context, character):
    return _render(context, panel_skills, "character_build/_panel_skills.html", character)


@register.simple_tag(takes_context=True)
def build_features_panel(context, character):
    return _render(context, panel_features, "character_build/_panel_features.html", character)


@register.simple_tag(takes_context=True)
def build_choices_count(context, character):
    if not character:
        return ""
    return _render(context, panel_choices, "character_build/_choices_count.html", character)


@register.simple_tag(takes_context=True)
def spell_picks_notice(context, character):
    from spells import panel_spells

    request = context.get("request")
    ctx = panel_spells.notice_context(request, character)
    if ctx is None:
        return ""
    return render_to_string("spells/_pick_notice.html", ctx, request=request)


@register.simple_tag(takes_context=True)
def spell_print_list(context, character):
    from spells import panel_spells

    levels = panel_spells.print_levels(character)
    if not levels:
        return ""
    return render_to_string(
        "spells/_sheet_spell_list.html", {"levels": levels}, request=context.get("request")
    )

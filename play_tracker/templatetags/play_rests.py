from django import template

from play_tracker import rests

register = template.Library()


@register.simple_tag
def rest_menu(tracker, state):
    return rests.menu(tracker, state)

from django import template
from django.conf import settings

from sandbox import room

register = template.Library()


@register.simple_tag
def demo_has_room():
    return room.demo_has_room()


@register.simple_tag
def demo_start_url():
    return settings.DEMO_SITE_URL.rstrip("/") + "/demo/"

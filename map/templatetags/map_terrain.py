from django import template

from map.forms import TerrainForm

register = template.Library()


@register.simple_tag
def terrain_form(tile):
    return TerrainForm(initial={"terrain": tile.terrain if tile else ""}, auto_id="tile-terrain-%s")

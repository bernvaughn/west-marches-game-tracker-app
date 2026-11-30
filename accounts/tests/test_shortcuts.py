"""Tests for the single-key shortcut data attributes rendered on the page.

The shortcut URLs come from data attributes on <body> (base.html), rendered
with reverse URLs only on club pages, so navigation never hard-codes /club/.
"""

import pytest
from django.urls import reverse

pytestmark = pytest.mark.django_db

SHORTCUT_ATTRIBUTES = {
    "home": ("club_home", "data-wm-shortcut-home"),
    "character": ("characters:index", "data-wm-shortcut-character"),
    "map": ("map:index", "data-wm-shortcut-map"),
    "quests": ("quests:index", "data-wm-shortcut-quests"),
    "shops": ("shops:index", "data-wm-shortcut-shops"),
    "downtime": ("downtime:play", "data-wm-shortcut-downtime"),
}


def test_shortcut_data_attributes_rendered_on_club_page(login, club, player):
    """On a club page the body carries the reverse URL for each shortcut."""
    body = login(player).get(reverse("club_home", args=[club.slug]), follow=True).content.decode()
    for key, (name, attribute) in SHORTCUT_ATTRIBUTES.items():
        expected = f'{attribute}="{reverse(name, args=[club.slug])}"'
        assert expected in body, f"missing {attribute} for {key}"


def test_shortcut_data_attributes_omitted_off_club_page(login, player):
    """Off a club page the body carries no shortcut data attributes."""
    body = login(player).get(reverse("home")).content.decode()
    for _key, (_name, attribute) in SHORTCUT_ATTRIBUTES.items():
        assert attribute not in body

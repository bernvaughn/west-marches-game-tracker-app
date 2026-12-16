"""The enchantment list shows a typed pattern name as plain text."""

import pytest
from django.urls import reverse

from items.models import Enchantment


@pytest.mark.story("U403")
def test_enchantment_list_escapes_html_in_name(client, db, club, club_admin, login):
    Enchantment.objects.create(club=club, name_pattern="<em>Flaming</em> {base}")
    client = login(club_admin)
    response = client.get(reverse("items:enchantments", args=[club.slug]))
    content = response.content.decode()
    assert "&lt;em&gt;Flaming&lt;/em&gt; {base}" in content
    assert "<em>Flaming</em>" not in content

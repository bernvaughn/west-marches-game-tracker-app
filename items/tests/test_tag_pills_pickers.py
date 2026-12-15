"""Item pickers show item tags as colored pills (U361)."""

import pytest
from django.template.loader import render_to_string
from django.urls import reverse

from accounts.models import Membership
from items.models import Item
from items.tests.factories import make_item_tag
from items.traits import default_color

pytestmark = [pytest.mark.django_db, pytest.mark.story("U361")]


def other_color(name):
    return "purple" if default_color(name) != "purple" else "teal"


def make_tagged(club, name="Thing", tags=(("Alpha", None), ("zeta", "purple"))):
    item = Item.objects.create(club=club, name=name, value_cp=10)
    for tag_name, color in tags:
        tag = make_item_tag(club, tag_name)
        if color:
            tag.color = color
            tag.save()
        item.tags.add(tag)
    return item


def search(client, club, q="Thing"):
    url = reverse("items:picker_search", args=[club.slug])
    return client.get(url + f"?q={q}").content.decode()


def assert_pills(html):
    assert html.index("Alpha") < html.index("zeta")
    assert f"wm-trait--{default_color('Alpha')}" in html
    assert "wm-trait--purple" in html
    assert 'aria-label="Tags"' in html
    assert 'bg-secondary-subtle text-secondary-emphasis">Alpha' not in html


def test_item_picker(login, club, club_admin):
    make_tagged(club)
    assert_pills(search(login(club_admin), club))


def test_item_picker_pick_url_branch(club):
    item = make_tagged(club)
    html = render_to_string(
        "items/_picker_results.html",
        {"items": [item], "query": "", "pick_url": "/x/"},
    )
    assert_pills(html)


def test_magic_picker(club):
    item = make_tagged(club)
    html = render_to_string(
        "starting_equipment/magic/_picker_results.html",
        {"items": [item], "query": "", "pick_url": "/x/", "rarity_label": "common"},
    )
    assert_pills(html)


def test_club_scoping(login, club, other_club, club_admin):
    chosen = other_color("Weapon")
    mine = Item.objects.create(club=club, name="Thing", value_cp=1)
    tag = make_item_tag(club, "Weapon")
    tag.color = chosen
    tag.save()
    mine.tags.add(tag)
    theirs = Item.objects.create(club=other_club, name="Thing", value_cp=1)
    theirs.tags.add(make_item_tag(other_club, "Weapon"))
    admin_b = Membership.objects.create(
        user=club_admin.__class__.objects.create_user("b@example.com", password="pw"),
        club=other_club,
        is_club_admin=True,
    ).user
    html = search(login(admin_b), other_club)
    assert f"wm-trait--{default_color('Weapon')}" in html
    assert f"wm-trait--{chosen}" not in html


def test_queries_do_not_grow(login, club, club_admin, django_assert_max_num_queries):
    client = login(club_admin)
    make_tagged(club, "Thing1")
    search(client, club)  # warm session/caches
    for n in range(2, 5):
        make_tagged(club, f"Thing{n}", tags=((f"t{n}", None), (f"u{n}", None)))
    with django_assert_max_num_queries(40) as ctx:
        search(client, club)
    few = len(ctx.captured_queries)
    for n in range(5, 9):
        make_tagged(club, f"Thing{n}", tags=((f"t{n}", None), (f"u{n}", None)))
    with django_assert_max_num_queries(few):
        search(client, club)

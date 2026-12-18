import re

import pytest
from django.urls import reverse

pytestmark = [pytest.mark.django_db]


def _pages(club, action):
    return [
        reverse("downtime:action_new", args=[club.slug]),
        reverse("downtime:action_edit", args=[club.slug, action.pk]),
    ]


@pytest.mark.story("U639")
def test_action_form_links_back(login, club, club_admin, action):
    back = reverse("downtime:actions", args=[club.slug])
    for url in _pages(club, action):
        body = login(club_admin).get(url).content.decode()
        assert body.count('class="wm-back-link') == 1
        start = body.index("Back to downtime actions")
        assert f'href="{back}"' in body[body.rindex("<a", 0, start) : start]


@pytest.mark.story("U642")
def test_action_form_has_no_hyphen_empty_mark(login, club, club_admin, action):
    for url in _pages(club, action):
        body = login(club_admin).get(url).content.decode()
        assert not re.search(r">\s*-\s*<", body)

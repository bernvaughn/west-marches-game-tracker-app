"""A refusal names who can open the page (U1070)."""

import pytest
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.template.loader import render_to_string
from django.urls import path, reverse

from config import urls as root_urls

ADMIN_SENTENCE = "Only club admins can open this page. Ask a club admin."
GM_SENTENCE = "Only game masters can open this page. Ask a game master."
EITHER_SENTENCE = "Only game masters and club admins can open this page."
OLD_SENTENCE = "This page is for someone else, such as another player or a game master."
OLD_CLOSING = "ask your game master"


def _free_text(request, club_slug):
    raise PermissionDenied("secret free text")


urlpatterns = [
    path("c/<slug:club_slug>/test-free-text/", login_required(_free_text)),
    path("c/<slug:club_slug>/test-ok/", lambda r, club_slug: HttpResponse("ok")),
] + root_urls.urlpatterns

pytestmark = [
    pytest.mark.story("U1070"),
    pytest.mark.urls("accounts.tests.test_refusal_wording"),
    pytest.mark.django_db,
]


def _refused(client, name, *args, club):
    response = client.get(reverse(name, args=[club.slug, *args]))
    assert response.status_code == 403
    return response.content.decode()


@pytest.mark.parametrize(
    "name,args",
    [
        ("quests:manage", []),
        ("items:create", []),
        ("accounts:starter_review", []),
        ("agent_access:change_detail", [1]),
    ],
)
def test_gm_refused_by_admin_page_sees_admin_sentence(login, game_master, club, name, args):
    body = _refused(login(game_master), name, *args, club=club)
    assert ADMIN_SENTENCE in body
    assert OLD_SENTENCE not in body
    assert OLD_CLOSING not in body


def test_admin_refused_by_gm_page_sees_gm_sentence(login, club_admin, club):
    body = _refused(login(club_admin), "agent_access:batches", club=club)
    assert GM_SENTENCE in body
    assert OLD_SENTENCE not in body


def test_player_refused_by_gm_or_admin_page(login, player, club):
    body = _refused(login(player), "goals:create", club=club)
    assert EITHER_SENTENCE in body
    assert OLD_SENTENCE not in body


def test_free_text_refusal_keeps_old_text(login, player, club):
    body = _refused(login(player), "accounts:starter_review", club=club)
    assert "secret free text" not in body
    response = login(player).get(f"/c/{club.slug}/test-free-text/")
    assert response.status_code == 403
    text = response.content.decode()
    assert "secret free text" not in text
    assert OLD_SENTENCE in text
    assert OLD_CLOSING in text


def test_starter_badge_has_title_for_gms():
    html = render_to_string("components/starter_badge.html")
    assert 'title="Starter example. A club admin reviews these."' in html
    assert ">Starter</span>" in html

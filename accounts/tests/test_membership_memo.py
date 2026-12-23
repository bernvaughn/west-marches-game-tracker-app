import pytest
from django.db import connection
from django.http import HttpResponse
from django.test import RequestFactory
from django.urls import reverse

from accounts.models import Membership
from accounts.permissions import is_game_master
from core.request_memo import RequestMemoMiddleware

pytestmark = pytest.mark.story("U563")


def _count(client, url):
    seen = {"membership": 0, "settings": 0}

    def wrapper(execute, sql, params, many, context):
        if sql.startswith("SELECT"):
            from_part, _, where = sql.partition(" WHERE ")
            if 'FROM "accounts_membership"' in from_part and (
                '"accounts_membership"."user_id"' in where
            ):
                seen["membership"] += 1
            if 'FROM "accounts_sitesettings"' in from_part:
                seen["settings"] += 1
        return execute(sql, params, many, context)

    with connection.execute_wrapper(wrapper):
        response = client.get(url)
    return response, seen


@pytest.mark.sheet_lazy
def test_sheet_sends_one_membership_query(club, player, character, login):
    client = login(player)
    url = reverse("characters:detail", args=[club.slug, character.pk])
    client.get(url)
    response, seen = _count(client, url)
    assert response.status_code == 200
    assert seen["membership"] <= 1
    assert seen["settings"] <= 1


def _give_url(club, character):
    return reverse("achievements:give", args=[club.slug, character.pk])


def test_promotion_applies_on_next_request(club, player, character, login):
    client = login(player)
    url = _give_url(club, character)
    assert client.get(url).status_code == 403
    Membership.objects.filter(user=player, club=club).update(is_game_master=True)
    assert client.get(url).status_code == 200


def test_deactivation_applies_on_next_request(club, player, character, login):
    from django.utils import timezone

    client = login(player)
    url = reverse("characters:detail", args=[club.slug, character.pk])
    assert client.get(url).status_code == 200
    Membership.objects.filter(user=player, club=club).update(deactivated_at=timezone.now())
    assert client.get(url).status_code == 403


def test_no_memo_outside_a_request(club, player):
    assert is_game_master(player, club) is False
    Membership.objects.filter(user=player, club=club).update(is_game_master=True)
    assert is_game_master(player, club) is True


def test_save_clears_memo_inside_a_request(club, player):
    def view(request):
        before = is_game_master(player, club)
        m = Membership.objects.get(user=player, club=club)
        m.is_game_master = True
        m.save()
        return HttpResponse(f"{before}-{is_game_master(player, club)}")

    response = RequestMemoMiddleware(view)(RequestFactory().get("/"))
    assert response.content == b"False-True"

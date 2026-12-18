import pytest
from django.db import IntegrityError, transaction
from django.urls import reverse

from accounts.models import Message
from ledger.models import AppendOnlyError
from rewards.models import RewardGrant, RewardRequestLine, SelfXP

pytestmark = pytest.mark.story("U698")

CLUB = {"club_slug": "club-a"}
OWNER_STUBS = [
    ("request_new", {"pk": 1}),
    ("character_rewards", {"pk": 1}),
    ("mark_nothing", {"pk": 1, "session_pk": 1}),
    ("outside_dismiss", {"pk": 1}),
]
GM_STUBS = [("grant", {"pk": 1}), ("grant_undo", {"pk": 1}), ("decline", {"pk": 1})]
POST_ONLY = {"mark_nothing", "outside_dismiss", "grant_undo"}


def url(name, kwargs):
    return reverse(f"rewards:{name}", kwargs={**CLUB, **kwargs})


@pytest.mark.django_db
@pytest.mark.parametrize(("name", "kwargs"), OWNER_STUBS + GM_STUBS)
def test_anonymous_is_sent_to_login(client, name, kwargs):
    response = client.post(url(name, kwargs))
    assert response.status_code == 302
    assert "login" in response["Location"]


@pytest.mark.django_db
@pytest.mark.parametrize(("name", "kwargs"), GM_STUBS)
def test_player_gets_403_on_gm_stubs(login, player, name, kwargs):
    assert login(player).post(url(name, kwargs)).status_code == 403


@pytest.mark.django_db
@pytest.mark.parametrize(("name", "kwargs"), GM_STUBS)
def test_gm_gets_404_on_gm_stubs(login, game_master, name, kwargs):
    assert login(game_master).post(url(name, kwargs)).status_code == 404


@pytest.mark.django_db
@pytest.mark.parametrize(("name", "kwargs"), OWNER_STUBS)
def test_member_gets_404_on_owner_stubs(login, player, name, kwargs):
    assert login(player).post(url(name, kwargs)).status_code == 404


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("name", "kwargs"), [s for s in OWNER_STUBS + GM_STUBS if s[0] in POST_ONLY]
)
def test_post_only_stubs_refuse_get(login, game_master, name, kwargs):
    assert login(game_master).get(url(name, kwargs)).status_code == 405


@pytest.mark.django_db
def test_line_needs_exactly_one_of_item_and_text(reward_request, item):
    for fields in ({"item": item, "text": "x"}, {}):
        with pytest.raises(IntegrityError), transaction.atomic():
            RewardRequestLine.objects.create(request=reward_request, **fields)


@pytest.mark.django_db
def test_line_quantity_must_be_positive(reward_request):
    with pytest.raises(IntegrityError), transaction.atomic():
        RewardRequestLine.objects.create(request=reward_request, text="x", quantity=0)


@pytest.mark.django_db
def test_only_one_active_grant_per_request(reward_grant, game_master):
    with pytest.raises(IntegrityError), transaction.atomic():
        RewardGrant.objects.create(
            request=reward_grant.request,
            character=reward_grant.character,
            session=reward_grant.session,
            created_by=game_master,
        )


@pytest.mark.django_db
def test_self_xp_is_append_only(character, played_session):
    row = SelfXP.objects.create(character=character, session=played_session, amount=50)
    row.amount = 60
    with pytest.raises(AppendOnlyError):
        row.save()
    with pytest.raises(AppendOnlyError):
        row.delete()


def test_message_kind_label():
    assert Message.Kind.REWARD_REQUEST.value == "reward_request"
    assert Message.Kind.REWARD_REQUEST.label == "Rewards earned in play"

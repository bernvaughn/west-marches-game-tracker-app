import pytest
from django.urls import reverse

from accounts.models import Message
from mail.models import EmailMessage, EmailPreference
from player_items.models import PlayerNotice
from rewards import states
from rewards.decline import NOTE_MAX, DeclineError, decline_request

pytestmark = [pytest.mark.story("U706"), pytest.mark.django_db]

NOTE = "The table kept that one."


@pytest.fixture
def url(club, reward_request):
    return reverse("rewards:decline", kwargs={"club_slug": club.slug, "pk": reward_request.pk})


@pytest.fixture
def mail_on(settings):
    settings.MAIL_ENABLED = True


def test_service_closes_and_records(reward_request, game_master):
    decline_request(reward_request, by=game_master, note=f"  {NOTE} ")
    reward_request.refresh_from_db()
    assert reward_request.message.status == Message.Status.CLOSED
    assert reward_request.decline_note == NOTE
    assert reward_request.decided_by == game_master
    assert reward_request.decided_at is not None
    assert NOTE in PlayerNotice.objects.get().text


@pytest.mark.parametrize("note", ["", "   ", None, "x" * (NOTE_MAX + 1)])
def test_service_bad_note_raises(reward_request, game_master, note):
    with pytest.raises(DeclineError):
        decline_request(reward_request, by=game_master, note=note)
    assert reward_request.message.status == Message.Status.OPEN


def test_service_max_note_passes(reward_request, game_master):
    decline_request(reward_request, by=game_master, note="x" * NOTE_MAX)


@pytest.mark.parametrize("status", [Message.Status.HANDLED, Message.Status.CLOSED])
def test_service_decided_raises(reward_request, game_master, status):
    Message.objects.filter(pk=reward_request.message_id).update(status=status)
    with pytest.raises(DeclineError):
        decline_request(reward_request, by=game_master, note=NOTE)
    assert not PlayerNotice.objects.exists()


def test_states_show_note(club, reward_request, game_master, character, played_session):
    decline_request(reward_request, by=game_master, note=NOTE)
    result = states.states_for(club, [(character.pk, played_session.pk)])
    rewards = result[(character.pk, played_session.pk)]
    for state in (rewards.loot, rewards.xp):
        assert state.state == states.NOTHING
        assert state.note == NOTE
        assert state.request_id == reward_request.pk
    assert rewards.points is None or rewards.points.state == states.OPEN


def test_email_with_note(reward_request, game_master, mail_on):
    decline_request(reward_request, by=game_master, note=NOTE)
    message = EmailMessage.objects.get()
    assert message.kind == EmailMessage.Kind.REWARD_REQUEST
    assert NOTE in message.payload.text


def test_email_off_still_notice(reward_request, game_master, mail_on):
    EmailPreference.objects.create(
        membership=reward_request.message.sender, kind="notice", enabled=False
    )
    decline_request(reward_request, by=game_master, note=NOTE)
    assert not EmailMessage.objects.exists()
    assert PlayerNotice.objects.count() == 1


def test_gm_get_page(login, game_master, url):
    response = login(game_master).get(url)
    assert response.status_code == 200
    assert "<html" in response.content.decode()


def test_htmx_get_fragment(login, game_master, url):
    response = login(game_master).get(url, HTTP_HX_REQUEST="true")
    html = response.content.decode()
    assert response.status_code == 200
    assert "modal-header" in html
    assert "<html" not in html


def test_admin_htmx_post(login, club_admin, url, reward_request):
    response = login(club_admin).post(url, {"note": NOTE}, HTTP_HX_REQUEST="true")
    assert response.status_code == 204
    assert "appModalClose" in response["HX-Trigger"]
    reward_request.refresh_from_db()
    assert reward_request.decline_note == NOTE


def test_gm_post_redirects_to_inbox(login, game_master, url):
    response = login(game_master).post(url, {"note": NOTE, "filter": "handled", "kind": "stock"})
    assert response.status_code == 302
    assert response["Location"].endswith("/review/?source=reward_requests")


def test_post_bad_back_values_fall_back(login, game_master, url):
    response = login(game_master).post(url, {"note": NOTE, "filter": "x", "kind": "A b"})
    assert response["Location"].endswith("/review/?source=reward_requests")


def test_empty_note_is_400(login, game_master, url, reward_request):
    response = login(game_master).post(url, {"note": " "})
    assert response.status_code == 400
    reward_request.message.refresh_from_db()
    assert reward_request.message.status == Message.Status.OPEN


def test_decided_post_is_400(login, game_master, url, reward_request):
    client = login(game_master)
    assert client.post(url, {"note": NOTE}).status_code == 302
    assert client.post(url, {"note": NOTE}).status_code == 400
    assert PlayerNotice.objects.count() == 1
    assert "already answered" in client.get(url).content.decode()


def test_player_is_403(login, player, url):
    client = login(player)
    assert client.get(url).status_code == 403
    assert client.post(url, {"note": NOTE}).status_code == 403


def test_other_club_is_404(login, game_master, other_club, url):
    wrong = url.replace("club-a", other_club.slug)
    assert login(game_master).get(wrong).status_code == 404


def test_htmx_400_fragment_shows_error_and_swaps(login, game_master, url):
    response = login(game_master).post(url, {"note": " "}, HTTP_HX_REQUEST="true")
    html = response.content.decode()
    assert response.status_code == 400
    assert "data-swap-on-400" in html
    assert "This field is required." in html

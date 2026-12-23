import pytest

from accounts.features import set_feature
from mail.models import EmailMessage, EmailPreference
from player_items.models import PlayerNotice
from rewards import notices


@pytest.fixture
def mail_on(settings):
    settings.MAIL_ENABLED = True


@pytest.mark.story("U700")
def test_notice_written(reward_request, character):
    text = notices.granted_text(reward_request)
    notices.notify_outcome(reward_request, "granted", text)
    notice = PlayerNotice.objects.get()
    assert notice.membership == character.owner
    assert notice.character == character
    assert notice.kind == PlayerNotice.Kind.GENERIC
    assert notice.text == text


@pytest.mark.story("U700")
def test_email_queued(reward_request, mail_on):
    notices.notify_outcome(reward_request, "granted", "Your request was granted.")
    message = EmailMessage.objects.get()
    assert message.kind == EmailMessage.Kind.REWARD_REQUEST
    assert "granted" in message.subject
    assert "Your request was granted." in message.payload.text
    assert f"/{reward_request.character.pk}" in message.payload.text
    assert "See your rewards:" in message.payload.text
    assert "/mail/unsubscribe/" in message.payload.text


@pytest.mark.story("U700")
def test_preference_off_skips_email(reward_request, mail_on):
    EmailPreference.objects.create(
        membership=reward_request.message.sender, kind="notice", enabled=False
    )
    notices.notify_outcome(reward_request, "declined", "No.")
    assert PlayerNotice.objects.count() == 1
    assert not EmailMessage.objects.exists()


@pytest.mark.story("U700")
def test_demo_mode_skips_email(reward_request, mail_on, settings):
    settings.DEMO_MODE = True
    notices.notify_outcome(reward_request, "granted", "Yes.")
    assert PlayerNotice.objects.count() == 1
    assert not EmailMessage.objects.exists()


@pytest.mark.story("U700")
def test_sessions_feature_off_still_emails(reward_request, mail_on, club):
    set_feature(club, "sessions", False)
    notices.notify_outcome(reward_request, "granted", "Yes.")
    assert EmailMessage.objects.filter(kind=EmailMessage.Kind.REWARD_REQUEST).count() == 1


@pytest.mark.story("U700")
def test_texts(reward_request, make_reward_request, character):
    assert "Goblin cave" in notices.granted_text(reward_request)
    assert "before joining the app" in notices.granted_text(make_reward_request(character, None))
    given = notices.describe_given(coins=500, items=[("Rope", 2)], xp=300)
    assert given == ["5 gp", "2 x Rope", "300 XP"]
    changed = notices.changed_text(reward_request, given)
    assert "5 gp, 2 x Rope and 300 XP" in changed
    assert "Nothing was given" in notices.changed_text(reward_request, [])
    assert notices.describe_given(points=1) == ["1 downtime point"]
    assert notices.declined_text(reward_request, "Table kept it").endswith(
        "Game master note: Table kept it"
    )


@pytest.mark.story("U700")
def test_bad_outcome(reward_request):
    with pytest.raises(ValueError):
        notices.notify_outcome(reward_request, "nope", "x")

from datetime import timedelta
from io import StringIO

import pytest
from django.contrib.sessions.models import Session
from django.core.management import CommandError, call_command
from django.utils import timezone
from oauth2_provider.models import get_access_token_model, get_application_model

from accounts.models import Membership
from core.models import UsedFormToken
from mail.models import EmailMessage, NoticeSent
from player_items.models import PlayerNotice

pytestmark = [pytest.mark.django_db, pytest.mark.story("U448")]


def ago(days):
    return timezone.now() - timedelta(days=days)


def run():
    out, err = StringIO(), StringIO()
    call_command("daily_cleanup", stdout=out, stderr=err)
    return out.getvalue()


def test_form_tokens_older_than_7_days_go(player):
    old = UsedFormToken.objects.create(token="a", user=player)
    new = UsedFormToken.objects.create(token="b", user=player)
    UsedFormToken.objects.filter(pk=old.pk).update(created=ago(8))
    UsedFormToken.objects.filter(pk=new.pk).update(created=ago(6))
    run()
    assert list(UsedFormToken.objects.values_list("token", flat=True)) == ["b"]


def test_old_notices_sent_go_but_newsletter_reminder_stays(player):
    K = NoticeSent.Kind
    for kind in (K.REMINDER, K.CANCEL, K.CHANGE, K.NEWSLETTER_REMINDER):
        NoticeSent.objects.create(kind=kind, key="k", user=player)
    NoticeSent.objects.create(kind=K.REMINDER, key="recent", user=player)
    NoticeSent.objects.exclude(key="recent").update(created=ago(91))
    NoticeSent.objects.filter(key="recent").update(created=ago(89))
    run()
    left = set(NoticeSent.objects.values_list("kind", "key"))
    assert left == {(K.NEWSLETTER_REMINDER, "k"), (K.REMINDER, "recent")}


def test_player_notices_by_dismissed_at(club, player):
    membership = Membership.objects.get(user=player, club=club)

    def make(text, dismissed, created=0):
        n = PlayerNotice.objects.create(membership=membership, club=club, kind="generic", text=text)
        PlayerNotice.objects.filter(pk=n.pk).update(
            dismissed_at=ago(dismissed) if dismissed else None, created=ago(created)
        )

    make("gone", 91)
    make("recent", 89)
    make("open", None, created=200)
    run()
    assert set(PlayerNotice.objects.values_list("text", flat=True)) == {"recent", "open"}


def test_expired_sessions_go():
    Session.objects.create(session_key="old", session_data="x", expire_date=ago(1))
    Session.objects.create(session_key="live", session_data="x", expire_date=ago(-1))
    run()
    assert list(Session.objects.values_list("session_key", flat=True)) == ["live"]


def test_expired_oauth_tokens_go(player):
    app = get_application_model().objects.create(
        name="app",
        client_type="public",
        authorization_grant_type="authorization-code",
        redirect_uris="http://localhost/cb",
    )
    Access = get_access_token_model()
    Access.objects.create(user=player, application=app, token="old", expires=ago(1), scope="")
    Access.objects.create(user=player, application=app, token="live", expires=ago(-1), scope="")
    run()
    assert list(Access.objects.values_list("token", flat=True)) == ["live"]


def test_emails_older_than_90_days_go(club):
    old = EmailMessage.objects.create(
        club=club, to_address="a@example.com", kind="welcome", subject="s"
    )
    new = EmailMessage.objects.create(
        club=club, to_address="b@example.com", kind="welcome", subject="s"
    )
    EmailMessage.objects.filter(pk=old.pk).update(created=ago(91))
    EmailMessage.objects.filter(pk=new.pk).update(created=ago(89))
    run()
    assert list(EmailMessage.objects.values_list("pk", flat=True)) == [new.pk]


def test_output_has_one_line_per_step():
    lines = [x for x in run().splitlines() if ": deleted " in x]
    names = [x.split(":")[0] for x in lines]
    assert names == [
        "sessions",
        "oauth_tokens",
        "emails",
        "form_tokens",
        "notices_sent",
        "player_notices",
    ]


def test_failed_step_does_not_stop_the_others(player, monkeypatch):
    from core.management.commands import daily_cleanup

    real = call_command

    def fake(name, *args, **kwargs):
        if name == "clearsessions":
            raise RuntimeError("boom")
        return real(name, *args, **kwargs)

    monkeypatch.setattr(daily_cleanup, "call_command", fake)
    old = UsedFormToken.objects.create(token="a", user=player)
    UsedFormToken.objects.filter(pk=old.pk).update(created=ago(8))
    with pytest.raises(CommandError, match="sessions"):
        run()
    assert not UsedFormToken.objects.exists()

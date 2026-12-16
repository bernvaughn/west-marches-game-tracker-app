import pytest
from django.urls import reverse
from django.utils import timezone
from oauth2_provider.models import (
    get_access_token_model,
    get_application_model,
    get_grant_model,
    get_refresh_token_model,
)

from accounts.models import Membership
from agent_access.models import AgentConnection, TokenAuditLog
from agent_access.revocation import revoke_all_for_user
from agent_access.tokens import create_token
from mail.tokens import issue

pytestmark = pytest.mark.django_db

STRONG = "Tr0ub4dor&3-horse-staple"


def _oauth_rows(user, n):
    App = get_application_model()
    for i in range(n):
        app = App.objects.create(
            name=f"app{i}",
            client_type="public",
            authorization_grant_type="authorization-code",
            redirect_uris="http://localhost/cb",
            user=None,
        )
        exp = timezone.now() + timezone.timedelta(hours=1)
        acc = get_access_token_model().objects.create(
            user=user, application=app, token=f"a{user.pk}{i}", expires=exp, scope="mcp"
        )
        get_refresh_token_model().objects.create(
            user=user, application=app, token=f"r{user.pk}{i}", access_token=acc
        )
        get_grant_model().objects.create(
            user=user,
            application=app,
            code=f"g{user.pk}{i}",
            expires=exp,
            redirect_uri="http://localhost/cb",
            scope="mcp",
        )


def _oauth_count(user):
    return sum(
        m.objects.filter(user=user).count()
        for m in (get_access_token_model(), get_refresh_token_model(), get_grant_model())
    )


@pytest.mark.story("U404")
def test_service_revokes_everything(club, other_club, player, other_player):
    c1, _ = create_token(player, club, "a")
    c2, _ = create_token(player, other_club, "b")
    keep, _ = create_token(other_player, club, "c")
    _oauth_rows(player, 2)
    _oauth_rows(other_player, 1)
    assert revoke_all_for_user(player, "email_reset") == 2
    for c in (c1, c2):
        c.refresh_from_db()
        assert c.revoked_at is not None
        log = TokenAuditLog.objects.get(connection=c, action=TokenAuditLog.Action.REVOKE)
        assert log.club_id == c.club_id
        assert log.metadata == {"source": "email_reset"}
    keep.refresh_from_db()
    assert keep.revoked_at is None
    assert _oauth_count(player) == 0
    assert _oauth_count(other_player) == 3


@pytest.mark.story("U404")
def test_already_revoked_gets_no_second_row(club, player):
    c, _ = create_token(player, club, "a")
    revoke_all_for_user(player, "welcome")
    revoke_all_for_user(player, "welcome")
    assert TokenAuditLog.objects.filter(connection=c, action="revoke").count() == 1


def _post(kind, club, player, club_admin, login, client):
    if kind == "email_reset":
        token = issue("password_reset", player)
        return client.post(f"/mail/reset/{token}/", {"password": STRONG, "confirm": STRONG})
    if kind == "welcome":
        token = issue("welcome", player, club=club)
        return client.post(f"/mail/welcome/{token}/", {"password": STRONG, "confirm": STRONG})
    player.must_change_password = True
    player.save(update_fields=["must_change_password"])
    m = Membership.objects.get(user=player, club=club)
    return login(club_admin).post(reverse("accounts:reset_password", args=[club.slug, m.pk]))


@pytest.mark.story("U404")
@pytest.mark.parametrize("kind", ["email_reset", "welcome", "admin_temporary"])
def test_reset_paths_revoke(
    kind, club, player, club_admin, login, client, django_capture_on_commit_callbacks
):
    c, _ = create_token(player, club, "a")
    _oauth_rows(player, 1)
    with django_capture_on_commit_callbacks(execute=True):
        _post(kind, club, player, club_admin, login, client)
    c.refresh_from_db()
    assert c.revoked_at is not None
    assert _oauth_count(player) == 0
    assert TokenAuditLog.objects.get(connection=c, action="revoke").metadata == {"source": kind}


def _change(client, **extra):
    return client.post(
        reverse("password_change"),
        {"old_password": "pw", "new_password1": STRONG, "new_password2": STRONG, **extra},
    )


@pytest.mark.story("U404")
def test_self_change_without_box_keeps_agents(
    club, player, login, django_capture_on_commit_callbacks
):
    c, _ = create_token(player, club, "a")
    with django_capture_on_commit_callbacks(execute=True):
        assert _change(login(player)).status_code == 302
    c.refresh_from_db()
    assert c.revoked_at is None


@pytest.mark.story("U404")
def test_self_change_with_box_revokes(club, player, login, django_capture_on_commit_callbacks):
    c, _ = create_token(player, club, "a")
    with django_capture_on_commit_callbacks(execute=True):
        assert _change(login(player), revoke_agents="on").status_code == 302
    c.refresh_from_db()
    assert c.revoked_at is not None
    assert TokenAuditLog.objects.get(connection=c, action="revoke").metadata == {
        "source": "self_change"
    }


@pytest.mark.story("U404")
def test_checkbox_only_with_live_connection(club, player, login):
    client = login(player)
    url = reverse("password_change")
    assert "revoke_agents" not in client.get(url).content.decode()
    c, _ = create_token(player, club, "a")
    AgentConnection.objects.filter(pk=c.pk).update(
        expires_at=timezone.now() - timezone.timedelta(days=1)
    )
    assert "revoke_agents" not in client.get(url).content.decode()
    AgentConnection.objects.filter(pk=c.pk).update(expires_at=None, revoked_at=timezone.now())
    assert "revoke_agents" not in client.get(url).content.decode()
    AgentConnection.objects.filter(pk=c.pk).update(revoked_at=None)
    html = client.get(url).content.decode()
    assert "Also disconnect my agents" in html
    assert "revoke_agents" in html

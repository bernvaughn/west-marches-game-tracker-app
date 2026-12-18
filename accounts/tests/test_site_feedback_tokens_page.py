import pytest
from django.urls import reverse

from accounts.models import SiteFeedback, SiteFeedbackStatusChange
from accounts.site_feedback_status import change_status
from agent_access.models import SiteFeedbackToken
from agent_access.site_tokens import create_site_token

LIST_URL = reverse("site_feedback_tokens")


@pytest.mark.django_db
@pytest.mark.story("A95")
def test_club_roles_get_403_and_see_no_token(site_admin, club_admin, game_master, login):
    token, _ = create_site_token(site_admin, "secret-label")
    revoke = reverse("site_feedback_token_revoke", args=[token.pk])
    for user in (club_admin, game_master):
        c = login(user)
        assert c.get(LIST_URL).status_code == 403
        assert c.post(LIST_URL, {"label": "x"}).status_code == 403
        assert c.post(revoke).status_code == 403
    assert SiteFeedbackToken.objects.count() == 1
    assert SiteFeedbackToken.objects.get().revoked_at is None


@pytest.mark.django_db
@pytest.mark.story("A95")
def test_site_admin_creates_lists_and_revokes(site_admin, login):
    c = login(site_admin)
    r = c.post(LIST_URL, {"label": "dev agent"})
    assert r.status_code == 200
    secret = r.context["new_secret"]
    assert secret in r.content.decode()
    token = SiteFeedbackToken.objects.get()
    assert token.token_hash != secret
    again = c.get(LIST_URL).content.decode()
    assert secret not in again
    assert token.token_hash not in again
    assert "dev agent" in again
    c.post(reverse("site_feedback_token_revoke", args=[token.pk]))
    token.refresh_from_db()
    assert token.revoked_at is not None
    assert "Revoked" in c.get(LIST_URL).content.decode()


@pytest.mark.django_db
@pytest.mark.story("U710")
def test_feedback_page_shows_note_link_and_agent_token(site_admin, club_admin, login):
    token, _ = create_site_token(site_admin, "dev agent")
    fb = SiteFeedback.objects.create(user=club_admin, body="Broken")
    change_status(
        fb, "handled", note="Covered by task", dev_link="https://example.com/t/1", token=token
    )
    page = login(site_admin).get(reverse("site_feedback"), {"status": "all"}).content.decode()
    assert "Covered by task" in page
    assert 'href="https://example.com/t/1"' in page
    assert 'rel="noopener noreferrer"' in page
    assert "agent token dev agent" in page
    assert "admin@example.com" not in page.split("Changed by")[1].split("</div>")[0]


@pytest.mark.django_db
@pytest.mark.story("U710")
def test_reopen_writes_history_row(site_admin, club_admin, login):
    fb = SiteFeedback.objects.create(user=club_admin, body="Broken", status="closed")
    r = login(site_admin).post(
        reverse("site_feedback_status", args=[fb.pk]), {"status": "open", "note": "Not fixed"}
    )
    assert r.status_code == 302
    fb.refresh_from_db()
    assert fb.status == "open"
    assert fb.status_note == "Not fixed"
    row = SiteFeedbackStatusChange.objects.get(feedback=fb)
    assert (row.from_status, row.to_status, row.changed_by) == ("closed", "open", site_admin)

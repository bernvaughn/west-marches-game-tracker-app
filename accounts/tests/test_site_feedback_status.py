import pytest

from accounts.models import SiteFeedback
from accounts.site_feedback_status import change_status
from agent_access.site_tokens import create_site_token

pytestmark = [pytest.mark.django_db, pytest.mark.story("A97")]


@pytest.fixture
def feedback(club_admin):
    return SiteFeedback.objects.create(user=club_admin, body="Broken")


@pytest.fixture
def token(site_admin):
    return create_site_token(site_admin, "dev agent")[0]


def test_token_change_writes_history(feedback, token):
    change_status(
        feedback, "handled", note="Task filed", dev_link="https://x.example/1", token=token
    )
    feedback.refresh_from_db()
    assert feedback.status == "handled"
    assert feedback.status_note == "Task filed"
    assert feedback.dev_link == "https://x.example/1"
    assert feedback.status_changed_at is not None
    assert feedback.changed_by_label == "agent token dev agent"
    row = feedback.status_changes.get()
    assert (row.from_status, row.to_status) == ("open", "handled")
    assert row.changed_by_token == token
    assert row.changed_by_label == "agent token dev agent"


def test_user_change_label_is_display_name(feedback, site_admin):
    change_status(feedback, "closed", note="", user=site_admin)
    feedback.refresh_from_db()
    assert feedback.changed_by_label == "Site"
    assert feedback.status_changes.get().changed_by_label == "Site"


def test_label_never_holds_email(feedback, site_admin):
    site_admin.display_name = ""
    site_admin.save()
    change_status(feedback, "closed", note="", user=site_admin)
    feedback.refresh_from_db()
    assert "@" not in feedback.changed_by_label
    assert "@" not in feedback.status_changes.get().changed_by_label


def test_same_status_again_adds_row(feedback, token):
    change_status(feedback, "handled", note="a", token=token)
    change_status(feedback, "handled", note="b", dev_link="https://x.example/2", token=token)
    rows = list(feedback.status_changes.all())
    assert [r.from_status for r in rows] == ["open", "handled"]
    feedback.refresh_from_db()
    assert feedback.dev_link == "https://x.example/2"


def test_reopen(feedback, token, site_admin):
    change_status(feedback, "closed", note="done", token=token)
    change_status(feedback, "open", note="", user=site_admin)
    feedback.refresh_from_db()
    assert feedback.status == "open"
    assert feedback.status_changed_by_token is None


@pytest.mark.parametrize(
    "kwargs",
    [
        {"status": "bogus", "note": "n"},
        {"status": "closed", "note": ""},
        {"status": "closed", "note": "x" * 501},
        {"status": "closed", "note": "n", "dev_link": "ftp://x.example"},
        {"status": "closed", "note": "n", "dev_link": "javascript:alert(1)"},
        {"status": "closed", "note": "n", "dev_link": "https://x.example/" + "a" * 500},
    ],
)
def test_token_rules(feedback, token, kwargs):
    with pytest.raises(ValueError):
        change_status(feedback, token=token, **kwargs)
    assert not feedback.status_changes.exists()


def test_exactly_one_actor(feedback, token, site_admin):
    with pytest.raises(ValueError):
        change_status(feedback, "closed", note="n")
    with pytest.raises(ValueError):
        change_status(feedback, "closed", note="n", user=site_admin, token=token)

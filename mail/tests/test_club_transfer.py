import pytest

from accounts import transfers
from accounts.models import ClubTransfer, Plan, User
from mail.models import EmailMessage

pytestmark = [pytest.mark.django_db, pytest.mark.story("U389")]


@pytest.fixture
def offer(club, django_capture_on_commit_callbacks):
    owner = User.objects.create_user("old@example.com", password="pw", plan=Plan.PLUS)
    receiver = User.objects.create_user("new@example.com", password="pw", plan=Plan.PLUS)
    club.owner = owner
    club.save(update_fields=["owner"])
    with django_capture_on_commit_callbacks(execute=True):
        return transfers.offer(club, receiver.email, owner)


def _notices():
    return EmailMessage.objects.filter(kind=EmailMessage.Kind.CLUB_TRANSFER)


@pytest.mark.parametrize(
    "action, word", [(transfers.accept, "accepted"), (transfers.decline, "declined")]
)
def test_both_owners_are_told(offer, django_capture_on_commit_callbacks, action, word):
    assert not _notices().exists()
    with django_capture_on_commit_callbacks(execute=True):
        action(offer, offer.to_owner)
    assert sorted(m.to_address for m in _notices()) == ["new@example.com", "old@example.com"]
    assert all(word in m.subject for m in _notices())


def test_cancel_sends_nothing(offer, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        transfers.cancel(offer, offer.from_owner)
    assert not _notices().exists()


def test_each_step_is_logged(offer, django_capture_on_commit_callbacks, caplog):
    with caplog.at_level("INFO", logger="mail.hooks_transfer"):
        with django_capture_on_commit_callbacks(execute=True):
            transfers.decline(offer, offer.to_owner)
    assert f"club transfer declined: id={offer.pk}" in caplog.text


def test_log_is_read_only_in_admin(offer, login, site_admin):
    client = login(site_admin)
    page = client.get("/admin/accounts/clubtransfer/")
    assert page.status_code == 200
    assert offer.club_name in page.content.decode()
    assert client.get("/admin/accounts/clubtransfer/add/").status_code == 403
    assert ClubTransfer.objects.count() == 1

import pytest
from accounts.models import ClubInviteLink, JoinRequest
from accounts.tests.test_seed_demo import MODELS as ACCOUNTS_MODELS
from accounts.tests.test_seed_demo import seed as accounts_seed
from django.conf import settings


@pytest.mark.story("U625")
def test_invite_links_demo_rows():
    club = accounts_seed(seed_demo=True)
    # Live link
    live_link = ClubInviteLink.objects.filter(club=club, label="Discord #recruiting").first()
    assert live_link is not None
    assert live_link.days == 30

    # Expired link
    expired_link = ClubInviteLink.objects.filter(club=club, label="Autumn one-shot sign-up").first()
    assert expired_link is not None
    assert expired_link.days == 1
    # Updated dates
    assert expired_link.created_at.month == 10  # October
    assert expired_link.expires_at.month == 10  # October


@pytest.mark.story("U626")
def test_invite_user_waiting():
    club = accounts_seed(seed_demo=True)
    # Waiting person
    rowan, _ = accounts_seed(seed_user=True, club=club, email="rowan@example.com", display_name="Rowan", password=None, must_change_password=False)
    # Ensure no JoinRequest exists for this club and user
    assert not JoinRequest.objects.filter(club=club, user=rowan).exists()
    # Ensure request_to_join can be called
    live_link = ClubInviteLink.objects.filter(club=club, label="Discord #recruiting").first()
    assert live_link is not None
    # This would raise if a JoinRequest already existed
    accounts_seed.request_to_join(live_link, rowan)


@pytest.mark.story("U626")
def test_invite_links_no_seeding_in_demo_mode():
    # In DEMO_MODE, links_enabled() should be False, so no links should be created
    from accounts.demo import links_enabled
    assert not links_enabled()
    # Run seed_demo with DEMO_MODE=True
    import os
    old_mode = os.environ.get("DEMO_MODE")
    os.environ["DEMO_MODE"] = "True"
    try:
        accounts_seed.seed_demo()
        # Verify no ClubInviteLink exists
        assert ClubInviteLink.objects.filter(club__slug="demo").count() == 0
        # Verify no JoinRequest exists
        assert JoinRequest.objects.count() == 0
    finally:
        if old_mode is None:
            os.environ.pop("DEMO_MODE", None)
        else:
            os.environ["DEMO_MODE"] = old_mode
import pytest
from agent_access.change_kinds import get
from agent_access.models import ProposedChange

from agent_access.previews import preview_for
from agent_access.tokens import create_token

from accounts.models import Club, Membership, User
from character_options.services import seed_default_options

STARTING_KINDS = [
    "starting_class_entry",
    "starting_class_entry_remove",
    "starting_background_entry",
    "starting_background_entry_remove",
    "starting_level_grant",
    "starting_level_remove",
    "starting_magic_entitlement",
    "starting_magic_remove",
]

STARTING_LABELS = {
    "starting_class_entry": "Starting class entry",
    "starting_class_entry_remove": "Remove starting class entry",
    "starting_background_entry": "Starting background entry",
    "starting_background_entry_remove": "Remove starting background entry",
    "starting_level_grant": "Starting level grant",
    "starting_level_remove": "Remove starting level grant",
    "starting_magic_entitlement": "Starting magic entitlement",
    "starting_magic_remove": "Remove starting magic entitlement",
}


@pytest.fixture
def gm_connection(db):
    club = Club.objects.create(name="Test Club", slug="test-club")
    seed_default_options(club)
    user = User.objects.create_user("gm@example.com", password="pw", display_name="GM")
    Membership.objects.create(user=user, club=club, is_game_master=True)
    connection, _ = create_token(user, club, "Test agent")
    return connection


@pytest.mark.django_db
def test_preview_for_all_kinds(gm_connection):
    """Test that preview_for works for all eight starting equipment kinds."""
    from agent_access.change_kinds import get
    from agent_access.models import ProposedChange

    for key in STARTING_KINDS:
        kind = get(key)
        change = ProposedChange(
            club=gm_connection.club,
            connection=gm_connection,
            kind=key,
            payload={
                "template_id": 999,  # non-existent template
                "template_name": "Test Template",
                "active_template_id": 1,  # some active template ID
            },
        )
        result = kind.preview(change)
        assert result is not None, f"Preview for {key} returned None"
        template_name, ctx = result
        assert "agent_access/changes/preview/starting_equipment.html" in template_name
        assert "before_blocks" in ctx
        assert "after_blocks" in ctx
        assert "not_active" in ctx
        assert "active_changed" in ctx


@pytest.mark.django_db
def test_preview_renders_template_with_notices(gm_connection):
    """Test that the real change detail view shows the three notices."""
    from agent_access.change_kinds import starting_class_entry
    from starting_equipment.models import StartingEquipmentTemplate

    # Create an active template in the club
    active_tpl = StartingEquipmentTemplate.objects.create(
        club=gm_connection.club, name="Current Active", is_active=True
    )

    change = ProposedChange.objects.create(
        club=gm_connection.club,
        connection=gm_connection,
        kind="starting_class_entry",
        payload={
            "template_id": 999,  # non-existent template
            "template_name": "Test Template",
            "active_template_id": active_tpl.pk,  # was active at proposal time
        }

    # Get the detail view
    from agent_access.views import ChangeDetailView
    from django.urls import reverse

    url = reverse("change-detail", args=[change.pk])
    response = gm_connection.client.get(url)
    assert response.status_code == 200

    # Check that the three notices are present in the response
    assert "not_active" in response.content.decode()
    assert "active_changed" in response.content.decode()
    assert "future_claims_only" in response.content.decode()


@pytest.mark.django_db
def test_preview_for_none_returns_none():
    """Test that preview_for returns None for None kind."""
    from agent_access.change_kinds.base import ChangeInvalid

    # Create a fake change with kind=None
    class FakeChange:
        def __init__(self):
            self.kind = None

    change = FakeChange()
    result = preview_for(change)
    assert result is None


@pytest.mark.django_db
def test_preview_for_all_kinds(gm_connection):
    """Test that preview_for works for all eight starting equipment kinds."""
    from agent_access.change_kinds import get

    for key in STARTING_KINDS:
        kind = get(key)
        change = ProposedChange(
            club=gm_connection.club,
            connection=gm_connection,
            kind=key,
            payload={
                "template_id": 999,  # non-existent template
                "template_name": "Test Template",
                "active_template_id": 1,  # some active template ID
            },
        )
        result = kind.preview(change)
        assert result is not None, f"Preview for {key} returned None"
        template_name, ctx = result
        assert "agent_access/changes/preview/starting_equipment.html" in template_name
        assert "before_blocks" in ctx
        assert "after_blocks" in ctx
        assert "not_active" in ctx
        assert "active_changed" in ctx


@pytest.mark.django_db
def test_preview_renders_template_with_notices(gm_connection):
    """Test that the real change detail view shows the three notices."""
    from agent_access.change_kinds import starting_class_entry
    from starting_equipment.models import StartingEquipmentTemplate

    # Create an active template in the club
    active_tpl = StartingEquipmentTemplate.objects.create(
        club=gm_connection.club, name="Current Active", is_active=True
    )

    change = ProposedChange.objects.create(
        club=gm_connection.club,
        connection=gm_connection,
        kind="starting_class_entry",
        payload={
            "template_id": 999,  # non-existent template
            "template_name": "Test Template",
            "active_template_id": active_tpl.pk,  # was active at proposal time
        }

    # Get the detail view
    from agent_access.views import ChangeDetailView
    from django.urls import reverse

    url = reverse("change-detail", args=[change.pk])
    response = gm_connection.client.get(url)
    assert response.status_code == 200

    # Check that the three notices are present in the response
    assert "not_active" in response.content.decode()
    assert "active_changed" in response.content.decode()
    assert "future_claims_only" in response.content.decode()


@pytest.mark.django_db
def test_preview_for_none_returns_none():
    """Test that preview_for returns None for None kind."""
    from agent_access.change_kinds.base import ChangeInvalid

    # Create a fake change with kind=None
    class FakeChange:
        def __init__(self):
            self.kind = None

    change = FakeChange()
    result = preview_for(change)
    assert result is None


@pytest.mark.django_db
def test_preview_for_all_kinds(gm_connection):
    """Test that preview_for works for all eight starting equipment kinds."""
    from agent_access.change_kinds import get

    for key in STARTING_KINDS:
        kind = get(key)
        change = ProposedChange(
            club=gm_connection.club,
            connection=gm_connection,
            kind=key,
            payload={
                "template_id": 999,  # non-existent template
                "template_name": "Test Template",
                "active_template_id": 1,  # some active template ID
            },
        )
        result = kind.preview(change)
        assert result is not None, f"Preview for {key} returned None"
        template_name, ctx = result
        assert "agent_access/changes/preview/starting_equipment.html" in template_name
        assert "before_blocks" in ctx
        assert "after_blocks" in ctx
        assert "not_active" in ctx
        assert "active_changed" in ctx


@pytest.mark.django_db
def test_preview_for_none_returns_none():
    """Test that preview_for returns None for None kind."""
    from agent_access.change_kinds.base import ChangeInvalid

    # Create a fake change with kind=None
    class FakeChange:
        def __init__(self):
            self.kind = None

    change = FakeChange()
    result = preview_for(change)
    assert result is None


@pytest.mark.django_db
def test_preview_for_none_returns_none():
    """Test that preview_for returns None for None kind."""
    from agent_access.change_kinds.base import ChangeInvalid

    # Create a fake change with kind=None
    class FakeChange:
        def __init__(self):
            self.kind = None

    change = FakeChange()
    result = preview_for(change)
    assert result is None


@pytest.mark.django_db
def test_preview_for_all_kinds(gm_connection):
    """Test that preview_for works for all eight starting equipment kinds."""
    from agent_access.change_kinds import get

    for key in STARTING_KINDS:
        kind = get(key)
        change = ProposedChange(
            club=gm_connection.club,
            connection=gm_connection,
            kind=key,
            payload={
                "template_id": 999,  # non-existent template
                "template_name": "Test Template",
                "active_template_id": 1,  # some active template ID
            },
        )
        result = kind.preview(change)
        assert result is not None, f"Preview for {key} returned None"
        template_name, ctx = result
        assert "agent_access/changes/preview/starting_equipment.html" in template_name
        assert "before_blocks" in ctx
        assert "after_blocks" in ctx
        assert "not_active" in ctx
        assert "active_changed" in ctx


@pytest.mark.django_db
def test_preview_for_none_returns_none():
    """Test that preview_for returns None for None kind."""
    from agent_access.change_kinds.base import ChangeInvalid

    # Create a fake change with kind=None
    class FakeChange:
        def __init__(self):
            self.kind = None

    change = FakeChange()
    result = preview_for(change)
    assert result is None


@pytest.mark.django_db
def test_preview_for_none_returns_none():
    """Test that preview_for returns None for None kind."""
    from agent_access.change_kinds.base import ChangeInvalid

    # Create a fake change with kind=None
    class FakeChange:
        def __init__(self):
            self.kind = None

    change = FakeChange()
    result = preview_for(change)
    assert result is None


@pytest.mark.django_db
def test_preview_for_all_kinds(gm_connection):
    """Test that preview_for works for all eight starting equipment kinds."""
    from agent_access.change_kinds import get

    for key in STARTING_KINDS:
        kind = get(key)
        change = ProposedChange(
            club=gm_connection.club,
            connection=gm_connection,
            kind=key,
            payload={
                "template_id": 999,  # non-existent template
                "template_name": "Test Template",
                "active_template_id": 1,  # some active template ID
            },
        )
        result = kind.preview(change)
        assert result is not None, f"Preview for {key} returned None"
        template_name, ctx = result
        assert "agent_access/changes/preview/starting_equipment.html" in template_name
        assert "before_blocks" in ctx
        assert "after_blocks" in ctx
        assert "not_active" in ctx
        assert "active_changed" in ctx


@pytest.mark.django_db
def test_preview_for_none_returns_none():
    """Test that preview_for returns None for None kind."""
    from agent_access.change_kinds.base import ChangeInvalid

    # Create a fake change with kind=None
    class FakeChange:
        def __init__(self):
            self.kind = None

    change = FakeChange()
    result = preview_for(change)
    assert result is None


@pytest.mark.django_db
def test_preview_for_none_returns_none():
    """Test that preview_for returns None for None kind."""
    from agent_access.change_kinds.base import ChangeInvalid

    # Create a fake change with kind=None
    class FakeChange:
        def __init__(self):
            self.kind = None

    change = FakeChange()
    result = preview_for(change)
    assert result is None


@pytest.mark.django_db
def test_preview_for_all_kinds(gm_connection):
    """Test that preview_for works for all eight starting equipment kinds."""
    from agent_access.change_kinds import get

    for key in STARTING_KINDS:
        kind = get(key)
        change = ProposedChange(
            club=gm_connection.club,
            connection=gm_connection,
            kind=key,
            payload={
                "template_id": 999,  # non-existent template
                "template_name": "Test Template",
                "active_template_id": 1,  # some active template ID
            },
        )
        result = kind.preview(change)
        assert result is not None, f"Preview for {key} returned None"
        template_name, ctx = result
        assert "agent_access/changes/preview/starting_equipment.html" in template_name
        assert "before_blocks" in ctx
        assert "after_blocks" in ctx
        assert "not_active" in ctx
        assert "active_changed" in ctx


@pytest.mark.django_db
def test_preview_for_none_returns_none():
    """Test that preview_for returns None for None kind."""
    from agent_access.change_kinds.base import ChangeInvalid

    # Create a fake change with kind=None
    class FakeChange:
        def __init__(self):
            self.kind = None

    change = FakeChange()
    result = preview_for(change)
    assert result is None


@pytest.mark.django_db
def test_preview_for_none_returns_none():
    """Test that preview_for returns None for None kind."""
    from agent_access.change_kinds.base import ChangeInvalid

    # Create a fake change with kind=None
    class FakeChange:
        def __init__(self):
            self.kind = None

    change = FakeChange()
    result = preview_for(change)
    assert result is None


@pytest.mark.django_db
def test_preview_for_all_kinds(gm_connection):
    """Test that preview_for works for all eight starting equipment kinds."""
    from agent_access.change_kinds import get

    for key in STARTING_KINDS:
        kind = get(key)
        change = ProposedChange(
            club=gm_connection.club,
            connection=gm_connection,
            kind=key,
            payload={
                "template_id": 999,  # non-existent template
                "template_name": "Test Template",
                "active_template_id": 1,  # some active template ID
            },
        )
        result = kind.preview(change)
        assert result is not None, f"Preview for {key} returned None"
        template_name, ctx = result
        assert "agent_access/changes/preview/starting_equipment.html" in template_name
        assert "before_blocks" in ctx
        assert "after_blocks" in ctx
        assert "not_active" in ctx
        assert "active_changed" in ctx


@pytest.mark.django_db
def test_preview_for_none_returns_none():
    """Test that preview_for returns None for None kind."""
    from agent_access.change_kinds.base import ChangeInvalid

    # Create a fake change with kind=None
    class FakeChange:
        def __init__(self):
            self.kind = None

    change = FakeChange()
    result = preview_for(change)
    assert result is None


@pytest.mark.django_db
def test_preview_for_none_returns_none():
    """Test that preview_for returns None for None kind."""
    from agent_access.change_kinds.base import ChangeInvalid

    # Create a fake change with kind=None
    class FakeChange:
        def __init__(self):
            self.kind = None

    change = FakeChange()
    result = preview_for(change)
    assert result is None
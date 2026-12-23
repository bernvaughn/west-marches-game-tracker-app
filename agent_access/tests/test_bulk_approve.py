"""Tests for bulk approve service, view and result block (S2)."""

import pytest
from django.test import Client
from django.urls import reverse

from accounts.models import Membership, User
from agent_access.models import ProposedChange
from agent_access.services.bulk import (
    BULK_APPROVE_LIMIT,
    BulkLimitExceeded,
    bulk_approve,
)
from agent_access.services.changes import undo
from agent_access.tokens import create_token
from shops.models import Shop

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def club_admin_user(club):
    user = User.objects.create_user("admin@example.com", password="pw", display_name="Admin")
    Membership.objects.create(user=user, club=club, is_club_admin=True)
    return user


@pytest.fixture
def club_admin(club_admin_user, login):
    return login(club_admin_user)


@pytest.fixture
def player_user(club):
    user = User.objects.create_user("player@example.com", password="pw", display_name="Player")
    Membership.objects.create(user=user, club=club)
    return user


@pytest.fixture
def player(player_user, login):
    return login(player_user)


@pytest.fixture
def game_master_user(club):
    user = User.objects.create_user("gm@example.com", password="pw", display_name="GM")
    Membership.objects.create(user=user, club=club, is_game_master=True)
    return user


@pytest.fixture
def game_master_client(game_master_user, login):
    return login(game_master_user)


@pytest.fixture
def other_club_gm_connection(other_club):
    user = User.objects.create_user("gm2@example.com", password="pw", display_name="GM Two")
    Membership.objects.create(user=user, club=other_club, is_game_master=True)
    conn, _ = create_token(user, other_club, "Other agent")
    return conn


@pytest.fixture
def gm_connection(game_master_user, club):
    # Returns conn only (not (conn, secret) tuple) -- differs from shared fixture
    conn, _ = create_token(game_master_user, club, "Test agent")
    return conn


def _shop_payload(name="The Wandering Cart", **overrides):
    """Create a valid shop_create payload with defaults."""
    defaults = {
        "name": name,
        "description": "A dusty shop on the corner.",
        "keeper_name": "Old Man Willow",
        "keeper_description": "Grumpy but fair.",
        "color": "forest",
        "silhouette": "hooded_trader",
        "building": "general_store",
        "street_position": 3,
        "symbol": "☿",
        "sell_percent": 120,
        "buy_percent": 60,
    }
    defaults.update(overrides)
    return defaults


@pytest.fixture
def pending_shop_create(gm_connection, club):
    """Create a pending shop_create proposal."""
    return ProposedChange.objects.create(
        club=club,
        connection=gm_connection,
        kind="shop_create",
        payload=_shop_payload("The Wandering Cart"),
        status=ProposedChange.Status.PENDING,
    )


@pytest.fixture
def approved_shop_create(gm_connection, club):
    """Create an approved shop_create proposal."""
    shop = Shop.objects.create(
        club=club,
        name="Approved Shop",
        description="",
        keeper_name="",
        keeper_description="",
        color="parchment",
        silhouette="hooded_trader",
        building="general_store",
        street_position=0,
        symbol="✅",
        sell_percent=100,
        buy_percent=50,
    )
    return ProposedChange.objects.create(
        club=club,
        connection=gm_connection,
        kind="shop_create",
        payload=_shop_payload("Approved Shop"),
        before={},
        applied=_shop_payload("Approved Shop"),
        target=shop,
        status=ProposedChange.Status.APPROVED,
    )


@pytest.fixture
def rejected_shop_create(gm_connection, club):
    """Create a rejected shop_create proposal."""
    return ProposedChange.objects.create(
        club=club,
        connection=gm_connection,
        kind="shop_create",
        payload=_shop_payload("Rejected Shop"),
        before={},
        status=ProposedChange.Status.REJECTED,
    )


@pytest.fixture
def child_proposal(gm_connection, club, pending_shop_create):
    """Create a child proposal (bundle child)."""
    return ProposedChange.objects.create(
        club=club,
        connection=gm_connection,
        kind="shop_create",
        payload=_shop_payload("Child Shop"),
        status=ProposedChange.Status.PENDING,
        parent=pending_shop_create,
    )


@pytest.fixture
def bundle_parent(gm_connection, club):
    """Create a bundle parent proposal."""
    return ProposedChange.objects.create(
        club=club,
        connection=gm_connection,
        kind="bundle",
        payload={"name": "Bundle Parent"},
        status=ProposedChange.Status.PENDING,
    )


@pytest.fixture
def bundle_child(gm_connection, club, bundle_parent):
    """Create a bundle child proposal."""
    return ProposedChange.objects.create(
        club=club,
        connection=gm_connection,
        kind="shop_create",
        payload=_shop_payload("Bundle Child Shop"),
        status=ProposedChange.Status.PENDING,
        parent=bundle_parent,
    )


@pytest.fixture
def edited_proposal(gm_connection, club):
    """Create a pending proposal with admin edits."""
    return ProposedChange.objects.create(
        club=club,
        connection=gm_connection,
        kind="shop_create",
        payload=_shop_payload("Original Name"),
        edited_payload=_shop_payload("Edited Name"),
        status=ProposedChange.Status.PENDING,
    )


# ---------------------------------------------------------------------------
# Service tests
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_bulk_approve_each_proposal_on_its_own(
    club, club_admin_user, gm_connection, pending_shop_create
):
    """Each proposal is approved on its own with single-approval checks."""
    ids = [str(pending_shop_create.pk)]
    result = bulk_approve(club, ids, club_admin_user)

    assert len(result.approved) == 1
    assert result.approved[0].pk == pending_shop_create.pk
    assert result.approved[0].kind_label == "Create shop"
    assert result.approved[0].name == "The Wandering Cart"

    pending_shop_create.refresh_from_db()
    assert pending_shop_create.status == ProposedChange.Status.APPROVED


@pytest.mark.django_db
def test_bulk_approve_refusal_leaves_others_approved(
    club, club_admin_user, gm_connection, pending_shop_create, approved_shop_create
):
    """A refusal leaves that proposal pending and the others approved."""
    ids = [str(pending_shop_create.pk), str(approved_shop_create.pk)]
    result = bulk_approve(club, ids, club_admin_user)

    # First is approved, second is refused
    assert len(result.approved) == 1
    assert result.approved[0].pk == pending_shop_create.pk
    assert len(result.refused) == 1
    assert result.refused[0].pk == approved_shop_create.pk
    assert "Not pending" in result.refused[0].reason

    # Pending one was approved
    pending_shop_create.refresh_from_db()
    assert pending_shop_create.status == ProposedChange.Status.APPROVED
    # Approved one stays approved
    approved_shop_create.refresh_from_db()
    assert approved_shop_create.status == ProposedChange.Status.APPROVED


@pytest.mark.django_db
def test_bulk_approve_non_pending_is_refusal(
    club, club_admin_user, approved_shop_create, rejected_shop_create
):
    """Non-pending proposals are refusal rows."""
    ids = [str(approved_shop_create.pk), str(rejected_shop_create.pk)]
    result = bulk_approve(club, ids, club_admin_user)

    assert len(result.approved) == 0
    assert len(result.refused) == 2
    for r in result.refused:
        assert "Not pending" in r.reason


@pytest.mark.django_db
def test_bulk_approve_child_is_refusal(club, club_admin_user, child_proposal):
    """Child proposals (bundle children) are refusal rows."""
    ids = [str(child_proposal.pk)]
    result = bulk_approve(club, ids, club_admin_user)

    assert len(result.approved) == 0
    assert len(result.refused) == 1
    assert result.refused[0].reason == "Not a top-level proposal"


@pytest.mark.django_db
def test_bulk_approve_other_club_is_refusal(club, club_admin_user, other_club_gm_connection):
    """Proposals from another club are refusal rows."""
    other_change = ProposedChange.objects.create(
        club=other_club_gm_connection.club,
        connection=other_club_gm_connection,
        kind="shop_create",
        payload=_shop_payload("Other Club Shop"),
        status=ProposedChange.Status.PENDING,
    )
    ids = [str(other_change.pk)]
    result = bulk_approve(club, ids, club_admin_user)

    assert len(result.approved) == 0
    assert len(result.refused) == 1
    assert result.refused[0].reason == "Not in this club"
    assert result.refused[0].name == f"#{other_change.pk}"


@pytest.mark.django_db
def test_bulk_approve_non_integer_is_refusal(club, club_admin_user):
    """Non-integer ids are refusal rows with pk=None."""
    ids = ["not-a-number", "abc"]
    result = bulk_approve(club, ids, club_admin_user)

    assert len(result.approved) == 0
    assert len(result.refused) == 2
    for r in result.refused:
        assert r.pk is None
        assert r.reason == "Not a valid proposal id"
        assert r.name in ["#not-a-number", "#abc"]


@pytest.mark.django_db
def test_bulk_approve_duplicates_count_once(
    club, club_admin_user, gm_connection, pending_shop_create
):
    """Duplicate ids count once (one audit entry, one row)."""
    ids = [str(pending_shop_create.pk), str(pending_shop_create.pk)]
    result = bulk_approve(club, ids, club_admin_user)

    assert len(result.approved) == 1
    assert len(result.refused) == 0

    # Check only one audit entry
    from agent_access.models import TokenAuditLog

    audit_count = TokenAuditLog.objects.filter(
        club=club, action=TokenAuditLog.Action.APPROVE
    ).count()
    assert audit_count == 1


@pytest.mark.django_db
def test_bulk_approve_limit_50_ok(club, club_admin_user, gm_connection):
    """50 distinct ids are ok."""
    # Create 50 pending proposals
    changes = []
    for i in range(BULK_APPROVE_LIMIT):
        change = ProposedChange.objects.create(
            club=club,
            connection=gm_connection,
            kind="shop_create",
            payload=_shop_payload(f"Shop {i}"),
            status=ProposedChange.Status.PENDING,
        )
        changes.append(change)

    ids = [str(c.pk) for c in changes]
    result = bulk_approve(club, ids, club_admin_user)

    assert len(result.approved) == BULK_APPROVE_LIMIT
    assert len(result.refused) == 0


@pytest.mark.django_db
def test_bulk_approve_limit_51_raises(club, club_admin_user, gm_connection):
    """51 distinct ids raise BulkLimitExceeded and approve none."""
    # Create 51 pending proposals
    changes = []
    for i in range(BULK_APPROVE_LIMIT + 1):
        change = ProposedChange.objects.create(
            club=club,
            connection=gm_connection,
            kind="shop_create",
            payload=_shop_payload(f"Shop {i}"),
            status=ProposedChange.Status.PENDING,
        )
        changes.append(change)

    ids = [str(c.pk) for c in changes]
    with pytest.raises(BulkLimitExceeded) as exc:
        bulk_approve(club, ids, club_admin_user)

    assert exc.value.limit == BULK_APPROVE_LIMIT
    assert exc.value.count == BULK_APPROVE_LIMIT + 1

    # None were approved - all stay pending
    for change in changes:
        change.refresh_from_db()
        assert change.status == ProposedChange.Status.PENDING


@pytest.mark.django_db
def test_bulk_approve_edited_proposal_uses_effective_payload(
    club, club_admin_user, edited_proposal
):
    """Edited proposal is approved with edits (effective_payload)."""
    ids = [str(edited_proposal.pk)]
    result = bulk_approve(club, ids, club_admin_user)

    assert len(result.approved) == 1
    assert result.approved[0].name == "Edited Name"

    edited_proposal.refresh_from_db()
    assert edited_proposal.status == ProposedChange.Status.APPROVED
    # The applied payload should have the edited name
    assert edited_proposal.applied.get("name") == "Edited Name"


@pytest.mark.django_db
def test_bulk_approve_bundle_child_is_refusal(club, club_admin_user, bundle_parent, bundle_child):
    """Bundle child is a refusal row when bulk approving."""
    # Test that the child is refused (not top-level)
    ids = [str(bundle_child.pk)]
    result = bulk_approve(club, ids, club_admin_user)

    assert len(result.approved) == 0
    assert len(result.refused) == 1
    assert result.refused[0].pk == bundle_child.pk
    assert result.refused[0].reason == "Not a top-level proposal"

    # The child should stay pending
    bundle_child.refresh_from_db()
    assert bundle_child.status == ProposedChange.Status.PENDING


@pytest.mark.django_db
def test_bulk_approve_audit_entries(
    club, club_admin_user, gm_connection, pending_shop_create, approved_shop_create
):
    """One TokenAuditLog APPROVE entry per approval and none for refusals."""
    from agent_access.models import TokenAuditLog

    # First clear any existing audit entries for this club
    TokenAuditLog.objects.filter(club=club).delete()

    ids = [str(pending_shop_create.pk), str(approved_shop_create.pk)]
    bulk_approve(club, ids, club_admin_user)

    approve_audits = TokenAuditLog.objects.filter(club=club, action=TokenAuditLog.Action.APPROVE)
    assert approve_audits.count() == 1
    assert approve_audits.first().metadata.get("edited") is False


@pytest.mark.django_db
def test_bulk_approve_undo_still_works(club, club_admin_user, gm_connection, pending_shop_create):
    """Undo of a bulk-approved change still works."""
    ids = [str(pending_shop_create.pk)]
    bulk_approve(club, ids, club_admin_user)

    pending_shop_create.refresh_from_db()
    assert pending_shop_create.status == ProposedChange.Status.APPROVED

    # Now undo it
    undo(pending_shop_create, club_admin_user)

    pending_shop_create.refresh_from_db()
    assert pending_shop_create.status == ProposedChange.Status.REVERSED


# ---------------------------------------------------------------------------
# View tests
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_bulk_approve_view_club_admin_only(
    club, game_master_client, player, gm_connection, pending_shop_create
):
    """Only club admin can POST to bulk approve."""
    url = reverse("agent_access:change_bulk_approve", args=[club.slug])
    data = {"change_ids": [str(pending_shop_create.pk)]}

    # Game master gets 403
    response = game_master_client.post(url, data)
    assert response.status_code == 403

    # Player gets 403
    response = player.post(url, data)
    assert response.status_code == 403


@pytest.mark.django_db
def test_bulk_approve_view_anonymous_redirects(club, gm_connection, pending_shop_create):
    """Anonymous POST redirects to login."""
    url = reverse("agent_access:change_bulk_approve", args=[club.slug])
    data = {"change_ids": [str(pending_shop_create.pk)]}

    client = Client()
    response = client.post(url, data)
    assert response.status_code == 302
    assert "/accounts/login/" in response.url


@pytest.mark.django_db
def test_bulk_approve_view_empty_selection(club, club_admin):
    """Empty change_ids gives info message and no session value."""
    url = reverse("agent_access:change_bulk_approve", args=[club.slug])
    response = club_admin.post(url, {"change_ids": []})

    assert response.status_code == 302
    # Check message
    messages = list(response.wsgi_request._messages)
    assert len(messages) == 1
    assert "Tick at least one proposal" in str(messages[0])
    # No session key set
    assert "wm_bulk_approve_result" not in club_admin.session


@pytest.mark.django_db
def test_bulk_approve_view_over_limit(club, club_admin, gm_connection):
    """51 ids give error message, nothing approved, no session key."""
    # Create 51 pending proposals
    changes = []
    for i in range(BULK_APPROVE_LIMIT + 1):
        change = ProposedChange.objects.create(
            club=club,
            connection=gm_connection,
            kind="shop_create",
            payload=_shop_payload(f"Shop {i}"),
            status=ProposedChange.Status.PENDING,
        )
        changes.append(change)

    url = reverse("agent_access:change_bulk_approve", args=[club.slug])
    data = {"change_ids": [str(c.pk) for c in changes]}
    response = club_admin.post(url, data, follow=True)

    # Should redirect to list with error message
    assert response.status_code == 200
    messages = list(response.wsgi_request._messages)
    assert any("Approve at most 50 at a time" in str(m) for m in messages)
    assert "wm_bulk_approve_result" not in club_admin.session

    # All stay pending
    for change in changes:
        change.refresh_from_db()
        assert change.status == ProposedChange.Status.PENDING


@pytest.mark.django_db
def test_bulk_approve_view_stores_result_and_redirects(
    club, club_admin, gm_connection, pending_shop_create
):
    """POST stores result in session and redirects to list."""
    url = reverse("agent_access:change_bulk_approve", args=[club.slug])
    data = {
        "change_ids": [str(pending_shop_create.pk)],
        "revs": f"{pending_shop_create.pk}:{pending_shop_create.revision}",
    }
    response = club_admin.post(url, data)

    assert response.status_code == 302
    assert response.url == reverse("agent_access:changes", args=[club.slug])

    # Session has result
    assert "wm_bulk_approve_result" in club_admin.session
    result_data = club_admin.session["wm_bulk_approve_result"]
    assert result_data["approved"][0]["pk"] == pending_shop_create.pk


@pytest.mark.django_db
def test_bulk_approve_view_follow_redirect_shows_result(
    club, club_admin, gm_connection, pending_shop_create
):
    """Follow redirect and see count, refusal reason and approved link in HTML."""
    url = reverse("agent_access:change_bulk_approve", args=[club.slug])
    data = {
        "change_ids": [str(pending_shop_create.pk)],
        "revs": f"{pending_shop_create.pk}:{pending_shop_create.revision}",
    }

    # POST to approve
    response = club_admin.post(url, data)
    assert response.status_code == 302

    # Now GET the list page - session should have the result
    list_url = reverse("agent_access:changes", args=[club.slug])
    response = club_admin.get(list_url)
    assert response.status_code == 200
    content = response.content.decode()
    # The template now uses "1 proposal approved" (singular for 1)
    assert "1 proposal approved" in content
    assert "The Wandering Cart" in content
    assert f'href="/c/{club.slug}/agent/proposed-changes/{pending_shop_create.pk}/"' in content


@pytest.mark.django_db
def test_bulk_approve_view_second_get_no_result(
    club, club_admin, gm_connection, pending_shop_create
):
    """A second GET of the list does not show the result again (session popped)."""
    url = reverse("agent_access:change_bulk_approve", args=[club.slug])
    data = {
        "change_ids": [str(pending_shop_create.pk)],
        "revs": f"{pending_shop_create.pk}:{pending_shop_create.revision}",
    }

    # First POST, then GET shows result
    club_admin.post(url, data)
    list_url = reverse("agent_access:changes", args=[club.slug])
    response = club_admin.get(list_url)
    content = response.content.decode()
    assert "1 proposal approved" in content

    # Second GET does not show result (session was popped)
    response = club_admin.get(list_url)
    content = response.content.decode()
    assert "1 proposal approved" not in content


@pytest.mark.django_db
def test_bulk_approve_view_get_405(club, club_admin):
    """GET gives 405 (contract test already covers but verify)."""
    url = reverse("agent_access:change_bulk_approve", args=[club.slug])
    response = club_admin.get(url)
    assert response.status_code == 405


# ---------------------------------------------------------------------------
# Result block HTML escaping tests
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_bulk_result_html_escapes_agent_written_name(club, club_admin, gm_connection):
    """Result block HTML escapes an agent-written name (<script> in name)."""
    # Create a proposal with a malicious name
    malicious_change = ProposedChange.objects.create(
        club=club,
        connection=gm_connection,
        kind="shop_create",
        payload=_shop_payload("<script>alert('xss')</script>"),
        status=ProposedChange.Status.PENDING,
    )

    # POST to bulk approve, then GET the list
    url = reverse("agent_access:change_bulk_approve", args=[club.slug])
    data = {
        "change_ids": [str(malicious_change.pk)],
        "revs": f"{malicious_change.pk}:{malicious_change.revision}",
    }
    club_admin.post(url, data)

    list_url = reverse("agent_access:changes", args=[club.slug])
    response = club_admin.get(list_url)
    content = response.content.decode()

    # The script tag should be escaped, not executed
    assert "&lt;script&gt;alert(&#x27;xss&#x27;)&lt;/script&gt;" in content
    assert "<script>alert('xss')</script>" not in content


@pytest.mark.story("A38")
@pytest.mark.django_db
def test_bulk_approve_enchantment_update_names_the_enchantment(
    club, club_admin_user, gm_connection
):
    from agent_access.change_kinds import get as get_kind
    from items.tests.factories import make_enchantment

    ench = make_enchantment(club, name_pattern="{base} +3", flat_cp=1000)
    kind = get_kind("enchantment_update")
    cleaned = kind.validate(club, {"enchantment_id": ench.pk, "flat_cp": 2500})
    conn = gm_connection[0] if isinstance(gm_connection, tuple) else gm_connection
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="enchantment_update",
        payload=cleaned,
        before=kind.snapshot(club, cleaned),
        status="pending",
    )
    result = bulk_approve(club, [str(change.pk)], club_admin_user)

    assert not result.refused
    assert result.approved[0].kind_label == "Change enchantment"
    assert result.approved[0].name == "{base} +3"
    ench.refresh_from_db()
    assert ench.flat_cp == 2500

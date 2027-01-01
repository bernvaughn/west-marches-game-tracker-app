import datetime

import pytest
from django.core.management import call_command
from django.urls import reverse

from accounts import approvals, invites
from accounts.approval_providers import left_characters, open_messages, waiting_join_requests
from accounts.models import Club, Membership, Message, User
from agent_access.approvals import pending_batches, pending_proposed_items
from agent_access.models import ProposedBatch, ProposedItem
from agent_access.tokens import create_token
from map.approvals import open_map_requests
from map.models import MapRequest
from tests.html_utils import strip_tokens

pytestmark = [pytest.mark.django_db, pytest.mark.story("U26")]


def _req(rf, user, club):
    request = rf.get("/")
    request.user = user
    request.club = club
    request.membership = Membership.objects.filter(user=user, club=club).first()
    return request


def _labels(rf, user, club):
    return {a.label: a.count for a in approvals.pending_approvals(_req(rf, user, club))}


def _seed(
    club,
    user,
    status_batch="pending",
    status_item="pending",
    status_req="requested",
    status_msg="open",
):
    conn, _ = create_token(user, club, f"agent-{club.slug}-{ProposedBatch.objects.count()}")
    ProposedBatch.objects.create(
        club=club,
        connection=conn,
        user=user,
        date=datetime.date.today(),
        idempotency_key=f"k{ProposedBatch.objects.count()}",
        status=status_batch,
    )
    ProposedItem.objects.create(club=club, name="Dagger", status=status_item)
    member = Membership.objects.filter(club=club).first()
    MapRequest.objects.create(club=club, kind="visit", requested_by=member, status=status_req)
    Message.objects.create(club=club, sender=member, body="hi", status=status_msg)


def test_registry_has_real_providers():
    providers = (
        pending_batches,
        pending_proposed_items,
        open_map_requests,
        open_messages,
        left_characters,
        waiting_join_requests,
    )
    for p in providers:
        assert p in approvals._providers


def test_game_master_counts(rf, club, game_master):
    _seed(club, game_master)
    assert _labels(rf, game_master, club) == {
        "Agent batches": 1,
        "Map requests": 1,
    }


def test_club_admin_counts(rf, club, club_admin, game_master):
    _seed(club, game_master)
    assert _labels(rf, club_admin, club) == {
        "Proposed items": 1,
        "Map requests": 1,
        "Messages": 1,
    }


def test_player_sees_nothing_and_no_menu(rf, club, player, game_master, login):
    _seed(club, game_master)
    assert _labels(rf, player, club) == {}
    html = login(player).get(reverse("club_home", args=[club.slug])).content.decode()
    assert "approvals-menu" not in html


def test_zero_hides_menu(club, game_master, login):
    html = login(game_master).get(reverse("club_home", args=[club.slug])).content.decode()
    assert "approvals-menu" not in html


def test_non_pending_not_counted(rf, club, game_master, club_admin):
    _seed(club, game_master, "confirmed", "approved", "declined", "handled")
    assert _labels(rf, game_master, club) == {}
    assert _labels(rf, club_admin, club) == {}


def test_clubs_stay_separate(rf, club, other_club, game_master, club_admin):
    _seed(club, game_master)
    from conftest import _member  # noqa: PLC0415

    other = _member(other_club, "b@example.com", "B", is_club_admin=True, is_game_master=True)
    assert _labels(rf, other, other_club) == {}
    _seed(other_club, other)
    ProposedItem.objects.create(club=other_club, name="Extra")
    assert _labels(rf, other, other_club)["Proposed items"] == 2
    assert "Proposed items" not in _labels(rf, game_master, club)


def test_rendered_badge_and_links(club, game_master, login):
    _seed(club, game_master)
    html = login(game_master).get(reverse("club_home", args=[club.slug])).content.decode()
    assert "approvals-menu" in html
    assert 'approvals-total">2<' in html
    assert reverse("agent_access:batches", args=[club.slug]) in html
    assert reverse("map:requests", args=[club.slug]) in html


def test_demo_gwen_badge(login):
    call_command("seed_demo")
    call_command("seed_demo")
    gwen = User.objects.get(email="gm@example.com")
    html = login(gwen).get("/c/demo/").content.decode()
    assert "approvals-menu" in html
    for label in (
        "Agent batches",
        "Proposed changes",
        "Proposed items",
        "Map requests",
        "Messages",
        "Downtime point requests",
        "Player items to review",
    ):
        assert label in html
    # 1 batch + 9 pending proposed changes (shop_create, item_create ×2,
    # item_update, downtime_action_create, shop_stock_update, bundle,
    # quest_create, rotation_create) +
    # 8 starting equipment proposals (class_entry, class_entry_remove,
    # background_entry, background_entry_remove, level_grant, level_remove,
    # magic_entitlement, magic_remove) +
    # 5 enchantment proposals (enchantment_create, enchantment_update,
    # enchantment_retire, enchanted_item_create, shop_stock_update) +
    # 1 proposed item + 1 map request + 4 messages (the original 3 plus the
    # magic item request inbox message) + 1 downtime request
    # + 3 player item review groups (Grandmother's locket, Lockpicks, Whetstone)
    # + 1 custom value group waiting for review (Tilda's species) + 1 open reward request message
    # + 1 retire-with-replacement proposal + 1 person waiting to join
    # + 1 pending guest table update
    # + 3 map and loot proposals (parcel_create, location_create, tile_visits) = 41
    assert 'approvals-total">41<' in html


def test_no_trade_or_transfer_category_for_any_role(rf, login):
    call_command("seed_demo")
    from django.template import Context, Template
    from django.urls import reverse

    from conftest import _member  # noqa: PLC0415
    from player_characters.models import Character

    club = Club.objects.get(slug="demo")
    player = User.objects.get(email="alice@example.com")
    gm = User.objects.get(email="gm@example.com")
    club_admin = _member(club, "ca@example.com", "Club Admin", is_club_admin=True)
    superuser = User.objects.get(email="admin@example.com")

    character = Character.objects.filter(club=club, owner__user=player).first()

    dropdown = Template("{% include 'components/_approvals_dropdown.html' %}")

    for role, user in (
        ("player", player),
        ("game master", gm),
        ("club admin", club_admin),
        ("superuser", superuser),
    ):
        request = _req(rf, user, club)
        labels = {a.label.lower() for a in approvals.pending_approvals(request)}
        assert not any("trade" in label or "transfer" in label for label in labels), role
        html = dropdown.render(Context(approvals.context_processor(request)))
        assert "trade" not in html.lower() and "transfer" not in html.lower(), role

    c = login(player)
    # Character detail page: no transfer link, no "In open trades" text, no "Held"
    detail_url = reverse("characters:detail", args=[club.slug, character.pk])
    detail_html = strip_tokens(c.get(detail_url))
    assert f"/c/{club.slug}/characters/transfer/" not in detail_html
    assert "In open trades" not in detail_html
    assert "Held" not in detail_html
    # Topbar: no Trades shortcut
    home_html = c.get(reverse("club_home", args=[club.slug]), follow=True).content.decode()
    nav = home_html[home_html.index('<nav class="site-header') :]
    nav = nav[: nav.index("</nav>")]
    assert 'aria-label="Trades"' not in nav
    # Character preview JSON: no open_trades key
    preview_url = reverse("characters:preview", args=[club.slug, character.pk])
    preview_data = c.get(preview_url).json()
    assert "open_trades" not in preview_data


def _waiting_request(club, admin, email="asker@example.com", confirmed=True):
    link = invites.create_link(club, created_by=admin)
    user = User.objects.create_user(email, password="pw", display_name="Asker")
    if not confirmed:
        user.email_unconfirmed_since = datetime.datetime.now(datetime.UTC)
        user.save()
    return invites.request_to_join(link, user)


@pytest.mark.story("U1360")
def test_admin_sees_people_waiting_to_join(rf, club, club_admin):
    _waiting_request(club, club_admin)
    _waiting_request(club, club_admin, "second@example.com")
    item = next(
        a
        for a in approvals.pending_approvals(_req(rf, club_admin, club))
        if a.label == "People waiting to join"
    )
    assert item.count == 2
    assert item.url == reverse("invites:requests", args=[club.slug])


@pytest.mark.story("U1360")
def test_game_master_without_admin_does_not_see_waiting_requests(rf, club, club_admin, game_master):
    _waiting_request(club, club_admin)
    assert "People waiting to join" not in _labels(rf, game_master, club)


@pytest.mark.story("U1360")
def test_unconfirmed_and_other_club_requests_are_not_counted(rf, club, club_admin):
    _waiting_request(club, club_admin, confirmed=False)
    other = Club.objects.create(name="Other Club", slug="other-club")
    other_admin = User.objects.create_user("oadmin@example.com", password="pw")
    Membership.objects.create(club=other, user=other_admin, is_club_admin=True)
    _waiting_request(other, other_admin, "far@example.com")
    assert _labels(rf, club_admin, club).get("People waiting to join", 0) == 0

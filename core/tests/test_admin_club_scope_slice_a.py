"""Admin club scoping, slice A: accounts, core, mail, sandbox, agent_access, ledger, items."""

import itertools
from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.models import (
    ClubInviteLink,
    ClubPosterSettings,
    ClubTransfer,
    JoinRequest,
    Membership,
    NavPin,
    SiteFeedback,
    SiteFeedbackStatusChange,
    User,
)
from agent_access.models import AgentConnection, ProposedBatch, ProposedLine
from core.models import ClubCatchUp, ClubExport
from core.tests.admin_club_scope import assert_club_scoped
from items.models import (
    ClubWeightSettings,
    ContainerOpening,
    ContainerSlot,
    ContainerSlotOption,
    Item,
    RecentItemPick,
)
from ledger.models import LedgerEntry, LedgerLine
from mail.models import (
    ClubMailSettings,
    EmailMessage,
    EmailPreference,
    OneTimeToken,
)
from player_characters.models import Character
from sandbox.models import DemoSandbox

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1052")]


_counter = itertools.count(1)


def _user(tag):
    tag = f"{tag}-{next(_counter)}"
    return User.objects.create_user(f"{tag}@example.com", password="pw", display_name=tag)


def _membership(club):
    return Membership.objects.create(user=_user(f"m-{club.slug}"), club=club)


def _character(club):
    return Character.objects.create(club=club, owner=_membership(club), name=f"Hero {club.slug}")


def _item(club):
    return Item.objects.create(club=club, name=f"Rope {club.slug}", value_cp=100)


def _entry(club):
    return LedgerEntry.objects.create(
        club=club, character=_character(club), kind=LedgerEntry.Kind.AWARD
    )


def _feedback(club):
    return SiteFeedback.objects.create(user=_user(f"f-{club.slug}"), club=club, body="Oops")


def _link(club):
    return ClubInviteLink.objects.create(
        club=club, created_by=_user(f"l-{club.slug}"), expires_at=timezone.now() + timedelta(1)
    )


def _transfer(club):
    return ClubTransfer.objects.create(
        club=club,
        club_name=club.name,
        club_slug=club.slug,
        from_owner=_user(f"from-{club.slug}"),
        to_owner=_user(f"to-{club.slug}"),
        created_by=_user(f"by-{club.slug}"),
        expires_at=timezone.now() + timedelta(1),
    )


def _status_change(club):
    return SiteFeedbackStatusChange.objects.create(
        feedback=_feedback(club), from_status="open", to_status="done"
    )


def _nav_pin(club):
    return NavPin.objects.create(membership=_membership(club), url_name="home")


def _batch(club):
    user = _user(f"b-{club.slug}")
    connection = AgentConnection.objects.create(user=user, club=club, label="c")
    return ProposedBatch.objects.create(
        club=club,
        connection=connection,
        user=user,
        date=timezone.localdate(),
        idempotency_key=f"key-{club.slug}",
    )


def _proposed_line(club):
    return ProposedLine.objects.create(
        batch=_batch(club), character=_character(club), item=_item(club), quantity=1
    )


def _slot(club):
    container = _item(club)
    return ContainerSlot.objects.create(container=container)


def _slot_option(club):
    return ContainerSlotOption.objects.create(slot=_slot(club), item=_item(club))


def _opening(club):
    entry = _entry(club)
    return ContainerOpening.objects.create(
        entry=entry, container=_item(club), character=entry.character
    )


def _recent_pick(club):
    return RecentItemPick.objects.create(membership=_membership(club), item=_item(club))


def _ledger_line(club):
    return LedgerLine.objects.create(entry=_entry(club), item=_item(club), quantity=1)


def _email_message(club):
    return EmailMessage.objects.create(
        club=club, kind="welcome", to_address=f"{club.slug}@example.com", subject="Hi"
    )


def _one_time_token(club):
    return OneTimeToken.objects.create(
        purpose="login",
        user=_user(f"t-{club.slug}"),
        club=club,
        token_hash=f"hash-{club.slug}",
        expires_at=timezone.now() + timedelta(1),
    )


def _email_preference(club):
    return EmailPreference.objects.create(membership=_membership(club), kind="reminder")


def _demo_sandbox(club):
    # The slot must be unique and in 1..MAX_SLOTS, so it cannot come from a primary key.
    slot = DemoSandbox.objects.count() + 1
    return DemoSandbox.objects.create(
        slot=slot, club=club, visitor=_user(f"v-{club.slug}"), claimed_at=timezone.now()
    )


def _join_request(club):
    return JoinRequest.objects.create(club=club, user=_user(f"j-{club.slug}"))


FACTORIES = {
    "ClubInviteLink": _link,
    "ClubPosterSettings": lambda club: ClubPosterSettings.objects.create(club=club),
    "ClubTransfer": _transfer,
    "JoinRequest": _join_request,
    "NavPin": _nav_pin,
    "SiteFeedbackStatusChange": _status_change,
    "ProposedLine": _proposed_line,
    "ClubCatchUp": lambda club: ClubCatchUp.objects.create(club=club, key="k"),
    "ClubExport": lambda club: ClubExport.objects.create(club=club),
    "ClubWeightSettings": lambda club: ClubWeightSettings.objects.create(club=club),
    "ContainerOpening": _opening,
    "ContainerSlot": _slot,
    "ContainerSlotOption": _slot_option,
    "RecentItemPick": _recent_pick,
    "LedgerLine": _ledger_line,
    "ClubMailSettings": lambda club: ClubMailSettings.objects.create(club=club),
    "EmailMessage": _email_message,
    "EmailPreference": _email_preference,
    "OneTimeToken": _one_time_token,
    "DemoSandbox": _demo_sandbox,
}


@pytest.mark.parametrize("name", sorted(FACTORIES))
def test_admin_list_and_form_are_club_scoped(name, club, other_club, site_admin, login):
    make = FACTORIES[name]
    obj = make(club)
    other_obj = make(other_club)
    assert_club_scoped(login(site_admin), obj, club, other_obj)


def test_ledger_line_changelist_query_count_is_flat(
    club, site_admin, login, django_assert_max_num_queries
):
    for _ in range(5):
        _ledger_line(club)
    client = login(site_admin)
    with django_assert_max_num_queries(15):
        response = client.get("/admin/ledger/ledgerline/")
    assert response.status_code == 200

"""A seated character is in the wrap-up whatever the player answered (U2456)."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership, User
from downtime.services import balance
from play_sessions.models import (
    PlayerRSVP,
    PlaySession,
    SessionAttendance,
    SessionSettings,
    SessionTable,
    TableUpdate,
)
from play_sessions.services_attendance import save_table_attendance
from play_sessions.table_updates import approve_update, payload_to_wrapup_data
from play_sessions.tables import default_table
from play_sessions.wrapup import WrapupData, WrapupError, save_wrapup
from play_sessions.wrapup_forms import WrapupForm
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U2456")]


@pytest.fixture
def session(club):
    return PlaySession.objects.create(
        club=club, title="Night", starts_at=timezone.now() - timedelta(hours=3)
    )


def _member(club, email, name):
    user = User.objects.create_user(email, password="pw", display_name=name)
    return Membership.objects.create(user=user, club=club)


def _answer(session, member, answer):
    if answer:
        PlayerRSVP.objects.create(session=session, member=member, answer=answer)


def _post(form):
    data = {"recap": "ok"}
    for pk in form.characters:
        if form[f"c{pk}-played"].value():
            data[f"c{pk}-played"] = "on"
        data[f"items_{pk}-TOTAL_FORMS"] = "0"
        data[f"items_{pk}-INITIAL_FORMS"] = "0"
    return data


def _setup(club, session, answer, named, game_master):
    yes = _member(club, "yes@test.com", "Yara")
    guest = _member(club, "g@test.com", "Mabel")
    _answer(session, yes, "yes")
    _answer(session, guest, answer)
    yara = Character.objects.create(name="Yara", club=club, owner=yes)
    mabel = Character.objects.create(name="Mabel", club=club, owner=guest)
    if named:
        table = SessionTable.objects.create(session=session, gm=game_master, name="Alpha")
    else:
        table = default_table(session)
    save_table_attendance(table, {yara.pk, mabel.pk}, game_master, also_member_ids={guest.pk})
    return table, yara, mabel, guest


@pytest.mark.parametrize("answer", ["maybe", "no", None])
@pytest.mark.parametrize("named", [True, False])
def test_seated_character_is_in_the_form_and_survives_the_save(
    club, session, game_master, answer, named
):
    table, yara, mabel, guest = _setup(club, session, answer, named, game_master)
    form = WrapupForm(session=session, club=club, table=table)
    assert mabel.pk in form.characters
    assert form[f"c{mabel.pk}-played"].value() is True

    bound = WrapupForm(_post(form), session=session, club=club, table=table)
    assert bound.is_valid(), bound.errors
    save_wrapup(session, game_master, bound.wrapup_data(), table=table)
    seat = SessionAttendance.objects.get(session=session, character=mabel)
    assert seat.played is True
    if named:
        assert seat.table == table
    rsvp = PlayerRSVP.objects.filter(session=session, member=guest).first()
    assert (rsvp.answer if rsvp else None) == answer


def test_unticking_still_removes_the_seat(club, session, game_master):
    table, yara, mabel, _ = _setup(club, session, "maybe", True, game_master)
    form = WrapupForm(session=session, club=club, table=table)
    data = _post(form)
    del data[f"c{mabel.pk}-played"]
    bound = WrapupForm(data, session=session, club=club, table=table)
    assert bound.is_valid(), bound.errors
    save_wrapup(session, game_master, bound.wrapup_data(), table=table)
    assert SessionAttendance.objects.get(session=session, character=mabel).played is False


def test_attendance_point_stays_after_the_wrapup(club, session, game_master):
    SessionSettings.objects.update_or_create(club=club, defaults={"award_points": 2})
    table, yara, mabel, _ = _setup(club, session, "maybe", True, game_master)
    before = balance(mabel)
    form = WrapupForm(session=session, club=club, table=table)
    bound = WrapupForm(_post(form), session=session, club=club, table=table)
    assert bound.is_valid(), bound.errors
    save_wrapup(session, game_master, bound.wrapup_data(), table=table)
    assert balance(mabel) == before


def test_missing_seated_character_stops_the_service(club, session, game_master):
    table, yara, mabel, _ = _setup(club, session, "maybe", True, game_master)
    with pytest.raises(WrapupError, match="Mabel"):
        save_wrapup(session, game_master, WrapupData(played={yara: True}), table=table)
    assert SessionAttendance.objects.get(session=session, character=mabel).played is True


def test_stale_page_without_the_row_names_the_character(club, session, game_master):
    table, yara, mabel, _ = _setup(club, session, "maybe", True, game_master)
    form = WrapupForm(session=session, club=club, table=table)
    data = {k: v for k, v in _post(form).items() if str(mabel.pk) not in k}
    bound = WrapupForm(data, session=session, club=club, table=table)
    assert not bound.is_valid()
    assert "Mabel" in " ".join(bound.non_field_errors())


def test_guest_gm_path_keeps_the_seated_maybe(club, session, game_master, login):
    guest_gm = _member(club, "ggm@test.com", "Gus")
    table = SessionTable.objects.create(
        session=session, gm=guest_gm.user, gm_is_guest=True, name="Cellar"
    )
    yes = _member(club, "yes@test.com", "Yara")
    maybe = _member(club, "maybe@test.com", "Mabel")
    _answer(session, yes, "yes")
    _answer(session, maybe, "maybe")
    yara = Character.objects.create(name="Yara", club=club, owner=yes)
    mabel = Character.objects.create(name="Mabel", club=club, owner=maybe)
    save_table_attendance(table, {yara.pk, mabel.pk}, game_master, also_member_ids={maybe.pk})

    form = WrapupForm(session=session, club=club, table=table)
    assert mabel.pk in form.characters
    payload = {"played": [yara.pk, mabel.pk], "characters": [], "recap": "x"}
    update = TableUpdate.objects.create(
        table=table, source=TableUpdate.Source.GUEST, proposed_by=guest_gm.user, payload=payload
    )
    url = reverse("play_sessions:table_update", args=[club.slug, session.pk, update.pk])
    response = login(game_master).get(url)
    assert mabel.pk in response.context["form"].characters
    review = WrapupForm(session=session, club=club, table=table)
    bound = WrapupForm(_post(review), session=session, club=club, table=table)
    assert bound.is_valid(), bound.errors
    approve_update(update, game_master, bound.wrapup_data(splits=False))
    assert SessionAttendance.objects.get(session=session, character=mabel).played is True
    assert payload_to_wrapup_data(payload, table).played

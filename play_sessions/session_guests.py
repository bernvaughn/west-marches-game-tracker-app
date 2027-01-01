"""Guest GMs named for one session, before any table is recorded."""

from django import forms

from accounts.models import Membership
from accounts.names import person_name

from . import core, tables
from .models import PlaySession, SessionGuestGM


def is_open(session):
    """True while the session is not canceled and some listed table has no active wrap-up."""
    return not session.cancelled and not tables.all_wrapped_up(session)


def _sorted(memberships):
    return sorted(memberships, key=lambda m: (person_name(m.user).lower(), m.pk))


def candidates(session):
    """Return current players of the club who are not yet named, by name."""
    named = SessionGuestGM.objects.filter(session=session).values("membership_id")
    members = (
        Membership.objects.current()
        .filter(
            club=session.club, is_game_master=False, is_club_admin=False, user__is_superuser=False
        )
        .exclude(pk__in=named)
        .select_related("user")
    )
    return _sorted(members)


def guests(session):
    """Return the named guest GM rows of the session, by name."""
    rows = SessionGuestGM.objects.filter(session=session).select_related("membership__user")
    return sorted(rows, key=lambda g: (person_name(g.membership.user).lower(), g.pk))


def can_name(user, session):
    """A GM or club admin may name or remove guests while the session is open."""
    return (
        user.is_authenticated and core.can_manage_sessions(user, session.club) and is_open(session)
    )


def is_session_guest(user, session):
    """True when the user is a current member named for this open session."""
    if not user.is_authenticated:
        return False
    named = SessionGuestGM.objects.filter(
        session=session,
        membership__user=user,
        membership__club=session.club,
        membership__deactivated_at__isnull=True,
    ).exists()
    return named and is_open(session)


def guest_sessions(user, club):
    """Return the open sessions of the club where the user is a session guest GM."""
    if not user.is_authenticated:
        return []
    sessions = PlaySession.objects.filter(
        club=club,
        cancelled=False,
        guest_gms__membership__user=user,
        guest_gms__membership__club=club,
        guest_gms__membership__deactivated_at__isnull=True,
    )
    found = list(sessions.distinct())
    if not found:
        return []
    unfinished = tables.unfinished_session_ids([s.pk for s in found])
    return [s for s in found if s.pk in unfinished]


class GuestPickForm(forms.Form):
    """Pick one candidate membership."""

    membership = forms.ChoiceField(label="Player", choices=[])

    def __init__(self, *args, session, **kwargs):
        super().__init__(*args, **kwargs)
        self.people = {str(m.pk): m for m in candidates(session)}
        self.fields["membership"].choices = [
            (pk, person_name(m.user)) for pk, m in self.people.items()
        ]

    def clean_membership(self):
        return self.people[self.cleaned_data["membership"]]

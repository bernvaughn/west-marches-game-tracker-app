"""Forms for session tables."""

from django import forms
from django.db import models

from accounts import activity
from accounts.models import Membership
from accounts.names import person_name

ME = "me"


def guest_candidates(session):
    """Return the club members who may run a table as a guest GM, active first.

    A candidate is a current member who is neither a GM nor a club admin
    and has no table in the session. Each user carries `activity_status`.
    """
    taken = session.tables.filter(gm__isnull=False).values("gm_id")
    members = list(
        Membership.objects.current()
        .filter(
            club=session.club, is_game_master=False, is_club_admin=False, user__is_superuser=False
        )
        .exclude(user_id__in=taken)
        .select_related("user")
    )
    status = activity.club_statuses(session.club)
    members.sort(key=lambda m: (activity.ORDER[status[m.pk]], m.user.display_name, m.user_id))
    users = []
    for m in members:
        m.user.activity_status = status[m.pk]
        users.append(m.user)
    return users


def gm_candidates(session, user=None):
    """Return current GMs and club admins with no table in the session, without `user`."""
    taken = session.tables.filter(gm__isnull=False).values("gm_id")
    members = (
        Membership.objects.current()
        .filter(club=session.club, user__is_superuser=False)
        .filter(models.Q(is_game_master=True) | models.Q(is_club_admin=True))
        .exclude(user_id__in=taken)
        .select_related("user")
    )
    users = [m.user for m in members if user is None or m.user_id != user.pk]
    users.sort(key=lambda u: (person_name(u).lower(), u.pk))
    return users


def _label(user):
    return activity.label(person_name(user), getattr(user, "activity_status", None))


class AddTableForm(forms.Form):
    name = forms.CharField(
        max_length=100,
        required=False,
        strip=True,
        label="Table name (optional)",
        help_text='Leave blank to show your name, for example "Sam\'s table".',
    )
    runner = forms.ChoiceField(
        required=False,
        label="Who runs it?",
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    def __init__(self, *args, session=None, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.candidates = guest_candidates(session) if session is not None else []
        self.gms = gm_candidates(session, user) if session is not None else []
        self.runner_is_guest = False
        me = []
        if session is not None and user is not None and not session.tables.filter(gm=user).exists():
            me = [(ME, "Me")]
        gm_choices = [(str(u.pk), _label(u)) for u in self.gms]
        guest_choices = [(str(u.pk), f"{_label(u)} (guest GM)") for u in self.candidates]
        groups = []
        if gm_choices:
            groups.append(("Game masters", gm_choices))
        if guest_choices:
            groups.append(("Players", guest_choices))
        self.fields["runner"].choices = me + groups
        self.me_choices = me
        self.runner_groups = groups
        self.has_choice = bool(me or groups)
        self.has_others = bool(groups)
        if self.gms:
            self.fields[
                "runner"
            ].help_text = "A club admin who is not a game master can also run a table."

    def clean_runner(self):
        value = self.cleaned_data.get("runner") or ME
        if value == ME:
            return ME
        for user in self.gms:
            if str(user.pk) == value:
                self.runner_is_guest = False
                return user
        for user in self.candidates:
            if str(user.pk) == value:
                self.runner_is_guest = True
                return user
        raise forms.ValidationError("Pick a member of the club.")


class GuestForm(forms.Form):
    guest = forms.ChoiceField(
        required=False,
        label="Guest GM",
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    def __init__(self, *args, session, current=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.candidates = guest_candidates(session)
        people = list(self.candidates)
        if current is not None:
            people.insert(0, current)
            self.candidates.append(current)
        self.fields["guest"].choices = [("", "No guest, I take it over")] + [
            (str(u.pk), _label(u)) for u in people
        ]
        self.fields["guest"].initial = str(current.pk) if current is not None else ""

    def clean_guest(self):
        value = self.cleaned_data.get("guest")
        if not value:
            return None
        for user in self.candidates:
            if str(user.pk) == value:
                return user
        raise forms.ValidationError("Pick a player of the club.")

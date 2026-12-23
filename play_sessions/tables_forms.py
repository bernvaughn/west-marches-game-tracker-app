"""Forms for session tables."""

from django import forms

from accounts.models import Membership, User

ME = "me"


def guest_candidates(session):
    """Return the club members who may run a table as a guest GM, by display name.

    A candidate is a current member who is neither a GM nor a club admin
    and has no table in the session.
    """
    taken = session.tables.filter(gm__isnull=False).values("gm_id")
    members = (
        Membership.objects.current()
        .filter(club=session.club, is_game_master=False, is_club_admin=False)
        .exclude(user_id__in=taken)
        .values("user_id")
    )
    return User.objects.filter(pk__in=members, is_superuser=False).order_by("display_name", "pk")


def _label(user):
    return user.display_name or user.email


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
        self.candidates = list(guest_candidates(session)) if session is not None else []
        choices = []
        if session is not None and user is not None and not session.tables.filter(gm=user).exists():
            choices.append((ME, "Me"))
        choices += [(str(u.pk), f"{_label(u)} (guest GM)") for u in self.candidates]
        self.fields["runner"].choices = choices
        self.has_choice = bool(choices)
        self.has_guests = bool(self.candidates)

    def clean_runner(self):
        value = self.cleaned_data.get("runner") or ME
        if value == ME:
            return ME
        for user in self.candidates:
            if str(user.pk) == value:
                return user
        raise forms.ValidationError("Pick a player of the club.")


class GuestForm(forms.Form):
    guest = forms.ChoiceField(
        required=False,
        label="Guest GM",
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    def __init__(self, *args, session, current=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.candidates = list(guest_candidates(session))
        people = list(self.candidates)
        if current is not None and current.pk not in {u.pk for u in people}:
            people.insert(0, current)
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

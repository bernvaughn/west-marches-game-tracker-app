"""Forms for attendance feature (P5, P6, P14, P15, P19)."""

from django import forms

from accounts import activity
from accounts.models import Membership
from player_characters.models import Character

from .models import PlayerRSVP, SessionTable
from .services_attendance import _seated_elsewhere, attendance_rows


class AddMemberForm(forms.Form):
    """Base form with the ``add_member`` field.

    It adds any club member who is not already "yes" (recorded as a yes RSVP by
    the GM). Each option is labelled with the member's current answer, e.g.
    "Bob (maybe)"; unanswered members show "no answer".
    """

    add_member = forms.ModelChoiceField(
        queryset=Membership.objects.none(),
        required=False,
        label="Add a member",
        widget=forms.Select(attrs={"class": "form-select"}),
        empty_label="Choose a member",
    )

    def __init__(self, club, session, *args, also_member_ids=(), **kwargs):
        super().__init__(*args, **kwargs)
        yes_member_ids = set(also_member_ids) | set(
            PlayerRSVP.objects.filter(session=session, answer=PlayerRSVP.Answer.YES).values_list(
                "member_id", flat=True
            )
        )
        self.fields["add_member"].queryset = (
            Membership.objects.for_club(club)
            .current()
            .exclude(id__in=yes_member_ids)
            .select_related("user")
            .order_by("user__display_name", "user__email")
        )

        status = activity.club_statuses(club)
        self.fields["add_member"].queryset = activity.rank_queryset(
            self.fields["add_member"].queryset, status
        )

        # Label each option with the member's answer so the GM can tell an
        # unanswered member from a maybe or a no.
        answers = {r.member_id: r.answer for r in PlayerRSVP.objects.filter(session=session)}

        def label_from_instance(member):
            answer = answers.get(member.id)
            if answer is None:
                answer_text = "no answer"
            else:
                answer_text = answer
            return activity.label(f"{member.user} ({answer_text})", status.get(member.id))

        self.fields["add_member"].label_from_instance = label_from_instance


class AttendanceForm(AddMemberForm):
    """Form for the attendance page.

    One ``members-<membership id>`` checkbox field per yes member, listing that
    member's active characters as checkboxes, plus the ``add_member`` field.
    """

    def __init__(self, club, session, *args, table=None, also_member_ids=(), **kwargs):
        super().__init__(club, session, *args, also_member_ids=also_member_ids, **kwargs)
        # One checkbox field per yes member, holding that member's active characters.
        elsewhere = _seated_elsewhere(session, table) if table is not None else {}
        for row in attendance_rows(session, club, also_member_ids=also_member_ids):
            member = row["member"]
            pks = [
                cr["character"].pk
                for cr in row["characters"]
                if cr["character"].pk not in elsewhere
            ]
            self.fields[f"members-{member.id}"] = forms.ModelMultipleChoiceField(
                queryset=Character.objects.filter(pk__in=pks),
                required=False,
                widget=forms.CheckboxSelectMultiple,
                label=str(member.user),
            )

    def member_field_names(self):
        """Return the names of the per-member character checkbox fields."""
        return [name for name in self.fields if name.startswith("members-")]


class SeatingForm(AddMemberForm):
    """Form for the seating page: a "came" tick and a table choice per character."""

    came = forms.MultipleChoiceField(required=False)

    def __init__(self, club, session, *args, rows, also_member_ids=(), **kwargs):
        super().__init__(club, session, *args, also_member_ids=also_member_ids, **kwargs)
        self.characters = {}
        self.table_choices = {}
        self.to_club_table = []
        for row in rows:
            for cr in row["characters"]:
                if cr["locked"]:
                    continue
                char = cr["character"]
                self.characters[char.pk] = char
                self.table_choices[char.pk] = cr["choices"]
                self.fields[f"table-{char.pk}"] = forms.ModelChoiceField(
                    queryset=SessionTable.objects.filter(pk__in=[t.pk for t in cr["choices"]]),
                    required=False,
                    empty_label="Choose a table",
                    label=f"Table for {char.name}",
                    widget=forms.Select(attrs={"class": "form-select"}),
                )
        self.fields["came"].choices = [(str(pk), c.name) for pk, c in self.characters.items()]

    def clean(self):
        cleaned = super().clean()
        came = set(cleaned.get("came") or [])
        for pk, choices in self.table_choices.items():
            name = f"table-{pk}"
            if name in self.errors:
                continue
            if str(pk) not in came:
                # A single choice posts a hidden table even for absent characters.
                if len(choices) == 1:
                    cleaned[name] = None
            elif cleaned.get(name) is None:
                default = next((table for table in choices if table.is_default), None)
                if default is None:
                    self.add_error(None, f"Choose a table for {self.characters[pk].name}.")
                else:
                    cleaned[name] = default
                    self.to_club_table.append(self.characters[pk].name)
        return cleaned

    def seats(self):
        """Return {character pk: table or None} for the service."""
        return {pk: self.cleaned_data[f"table-{pk}"] for pk in self.characters}


class RsvpForMemberForm(forms.Form):
    """Form for a GM/admin to set a per-player RSVP for any club member."""

    member = forms.ModelChoiceField(
        queryset=Membership.objects.none(),
        required=True,
    )
    answer = forms.ChoiceField(
        choices=PlayerRSVP.Answer.choices,
        required=True,
    )

    def __init__(self, club, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["member"].queryset = Membership.objects.for_club(club).current()

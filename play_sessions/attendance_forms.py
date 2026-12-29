"""Forms for attendance feature (P5, P6, P14, P15, P19)."""

from django import forms

from accounts import activity
from accounts.models import Membership
from player_characters.models import Character

from .models import PlayerRSVP, SessionTable
from .services_attendance import _seated_elsewhere, active_characters, attendance_rows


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
    """Validate both layouts against the same editable character and table pairs."""

    layout = forms.ChoiceField(
        choices=[("player", "By player"), ("table", "By table")],
        required=False,
        widget=forms.HiddenInput,
    )
    came = forms.MultipleChoiceField(required=False)

    def __init__(self, club, session, *args, rows, open_tables, also_member_ids=(), **kwargs):
        super().__init__(club, session, *args, also_member_ids=also_member_ids, **kwargs)
        member_field = self.fields.pop("add_member")
        owners = {char.owner_id for char in active_characters(club)}
        listed = {row["member"].pk for row in rows}
        self.candidates = [
            (member, member_field.label_from_instance(member), member.pk in owners)
            for member in member_field.queryset
            if member.pk not in listed
        ]
        self.can_add = any(eligible for _, _, eligible in self.candidates)
        self.fields["add_members"] = forms.ModelMultipleChoiceField(
            queryset=member_field.queryset.filter(pk__in=owners - listed),
            required=False,
            widget=forms.CheckboxSelectMultiple,
        )
        self.tables = {str(t.pk): t for t in open_tables}
        self.characters = {}
        self.by_table = {key: [] for key in self.tables}
        self.to_club_table = []
        for row in rows:
            for cr in row["characters"]:
                if cr["locked"]:
                    continue
                char = cr["character"]
                self.characters[char.pk] = cr
                for table in cr["choices"]:
                    self.by_table[str(table.pk)].append((row["player_name"], cr))
                self.fields[f"table-{char.pk}"] = forms.ModelChoiceField(
                    queryset=SessionTable.objects.filter(pk__in=[t.pk for t in cr["choices"]]),
                    required=False,
                )
        self.fields["came"].choices = [
            (str(pk), cr["character"].name) for pk, cr in self.characters.items()
        ]
        for key, candidates in self.by_table.items():
            self.fields[f"at-{key}"] = forms.MultipleChoiceField(
                required=False,
                choices=[(str(cr["character"].pk), cr["character"].name) for _, cr in candidates],
            )

    def clean(self):
        cleaned = super().clean()
        self.picks = {}
        self.to_club_table = []
        self._seats = dict.fromkeys(self.characters)
        by_table = cleaned.get("layout") == "table"
        came = set(cleaned.get("came") or [])
        for pk, cr in self.characters.items():
            name = f"table-{pk}"
            checked = str(pk) in came
            chosen = cleaned.get(name)
            key = str(chosen.pk) if chosen else ""
            # In table mode only preserve unfinished player edits from hidden inputs.
            if not by_table or checked != bool(key):
                self.picks[pk] = (checked, key)
            if by_table or name in self.errors:
                continue
            if not checked:
                # A single choice posts a hidden table even for absent characters.
                if len(cr["choices"]) == 1:
                    chosen = None
            elif chosen is None:
                chosen = next((t for t in cr["choices"] if t.is_default), None)
                if chosen:
                    self.to_club_table.append(cr["character"].name)
            self._seats[pk] = chosen
        if by_table:
            assigned = set()
            for key, table in self.tables.items():
                field = f"at-{key}"
                if field in self.errors:
                    self.add_error(None, f"One of these characters cannot sit at {table.label}.")
                for value in set(cleaned.get(field, [])):
                    pk = int(value)
                    if pk in assigned:
                        char = self.characters[pk]["character"]
                        self.add_error(None, f"{char.name} is ticked at two tables.")
                    assigned.add(pk)
                    self.picks[pk] = (True, key)
                    self._seats[pk] = table
        return cleaned

    def seats(self):
        """Return {character pk: table or None}. A character with no table is absent."""
        return self._seats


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

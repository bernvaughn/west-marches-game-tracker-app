from django import forms

from mail.service import email_enabled


class WhitelistForm(forms.Form):
    email = forms.EmailField()
    display_name = forms.CharField(max_length=100, required=False)
    is_club_admin = forms.BooleanField(
        required=False,
        label="Club admin",
        help_text="Manages members, items, shops, maps and the inbox.",
    )
    is_game_master = forms.BooleanField(
        required=False,
        label="Game master",
        help_text="Runs games and awards loot.",
    )
    character_name = forms.CharField(max_length=200, required=False)
    send_welcome_link = forms.BooleanField(
        required=False,
        label="Email them a sign-in link",
        help_text="Sends a 7-day sign-in link instead of showing a temporary password",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["send_welcome_link"].initial = email_enabled()

    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()


class RolesForm(forms.Form):
    is_club_admin = forms.BooleanField(
        required=False,
        label="Club admin",
        help_text="Manages members, items, shops, maps and the inbox.",
    )
    is_game_master = forms.BooleanField(
        required=False,
        label="Game master",
        help_text="Runs games and awards loot.",
    )


class DeactivateForm(forms.Form):
    reason = forms.ChoiceField(
        choices=[("", "Choose a reason"), ("left", "Left"), ("removed", "Removed")]
    )
    note = forms.CharField(
        required=False,
        max_length=2000,
        widget=forms.Textarea(attrs={"rows": 3}),
        help_text="Only club admins see this.",
    )


class BulkInviteForm(forms.Form):
    lines = forms.CharField(
        label="People",
        widget=forms.Textarea(
            attrs={"rows": 8, "placeholder": "ann@example.com\nBo <bo@example.com>"}
        ),
        help_text=("One person per line: email, Name <email> or email, name. At most 50 people."),
    )
    role = forms.ChoiceField(
        label="Role for everyone in this list",
        choices=[("player", "Player"), ("gm", "Game master"), ("admin", "Club admin")],
        initial="player",
    )
    send_welcome_link = forms.BooleanField(
        required=False,
        label="Email each person a sign-in link",
        help_text="Sends a 7-day sign-in link instead of showing a temporary password",
    )

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("prefix", "bulk")
        super().__init__(*args, **kwargs)
        self.fields["send_welcome_link"].initial = email_enabled()

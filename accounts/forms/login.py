from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import ValidationError

from accounts.passwords import temporary_password_expired


class CaseInsensitiveEmailAuthenticationForm(AuthenticationForm):
    """Authentication form that lower-cases the email (username) before lookup.

    Emails are stored lower-cased (UserManager.normalize_email, WhitelistForm,
    get_or_create_member). Django's default ModelBackend looks up USERNAME_FIELD
    (email) case-sensitively, so "Bob@Example.COM" fails to match a stored
    "bob@example.com". Lower-casing the input here makes login case-insensitive.
    """

    def clean_username(self):
        username = self.cleaned_data.get("username")
        if username:
            username = username.lower()
        return username

    def confirm_login_allowed(self, user):
        # Django calls this only after a correct password, so a wrong password
        # never shows the expired message.
        super().confirm_login_allowed(user)
        if temporary_password_expired(user):
            raise ValidationError(
                "This temporary password has expired.", code="temporary_password_expired"
            )

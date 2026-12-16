from django.contrib.auth.forms import PasswordChangeForm


class ClearFlagPasswordChangeForm(PasswordChangeForm):
    """Password change form. A later slice adds the agent disconnect field."""

from django import forms
from django.contrib.auth.forms import PasswordChangeForm
from django.db.models import Q
from django.utils import timezone


class ClearFlagPasswordChangeForm(PasswordChangeForm):
    """Password change form. Offers to disconnect agents when the user has a live one."""

    def __init__(self, user, *args, **kwargs):
        super().__init__(user, *args, **kwargs)
        live = (
            user.agent_connections.filter(revoked_at__isnull=True)
            .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=timezone.now()))
            .exists()
        )
        if live:
            self.fields["revoke_agents"] = forms.BooleanField(
                required=False,
                initial=False,
                label="Also disconnect my agents",
                help_text="Your agents must connect again after this.",
            )

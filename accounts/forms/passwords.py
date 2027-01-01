from django import forms
from django.contrib.auth.forms import PasswordChangeForm
from django.db.models import Q
from django.utils import timezone

from accounts.passwords import (
    check_password_rules,
    password_rules,
    rules_failed_message,
    rules_html,
)


class ClearFlagPasswordChangeForm(PasswordChangeForm):
    """Password change form. Offers to disconnect agents when the user has a live one."""

    def __init__(self, user, *args, **kwargs):
        super().__init__(user, *args, **kwargs)
        if user.must_change_password:
            # A temporary password was not chosen by the person, so do not ask for it.
            del self.fields["old_password"]
        self.fields["new_password1"].help_text = rules_html(password_rules(user=user)[0])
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

    def validate_password_for_user(self, user, password_field_name="new_password2"):
        """Mark each failed rule in the checklist and add one summary error."""
        password = self.cleaned_data.get(password_field_name)
        if not password:
            return
        rules, other_messages, failed = check_password_rules(password, user)
        # The bound field caches help_text, so set it where the template reads it.
        self["new_password1"].help_text = rules_html(rules)
        if failed:
            self.add_error(password_field_name, rules_failed_message(other_messages))

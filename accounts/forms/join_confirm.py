"""Choose a replacement password when confirming in another browser."""

from django.contrib.auth.forms import SetPasswordForm

from accounts.passwords import (
    check_password_rules,
    password_rules,
    rules_failed_message,
    rules_html,
)


class JoinConfirmPasswordForm(SetPasswordForm):
    def __init__(self, user, *args, **kwargs):
        super().__init__(user, *args, **kwargs)
        self.fields["new_password1"].help_text = rules_html(password_rules(user=user)[0])
        self.fields["new_password2"].label = "New password again"

    def validate_password_for_user(self, user, password_field_name="new_password2"):
        password = self.cleaned_data.get(password_field_name)
        if not password:
            return
        rules, other_messages, failed = check_password_rules(password, user)
        self["new_password1"].help_text = rules_html(rules)
        if failed:
            self.add_error(password_field_name, rules_failed_message(other_messages))

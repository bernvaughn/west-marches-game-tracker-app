"""Forms for mail app."""

from django import forms
from django.core.exceptions import ValidationError


class ChangeEmailForm(forms.Form):
    """Form for requesting an email change."""

    new_email = forms.EmailField(
        label="New email address",
        required=True,
        widget=forms.EmailInput(attrs={"autocomplete": "email"}),
        error_messages={
            "required": "Enter an email address.",
            "invalid": "Enter a valid email address.",
        },
    )

    current_password = forms.CharField(
        label="Current password",
        required=True,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
        error_messages={
            "required": "Enter your current password.",
        },
    )

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_current_password(self):
        value = self.cleaned_data.get("current_password")
        if not (self.user and self.user.check_password(value)):
            raise ValidationError("That password is not correct.")
        return value

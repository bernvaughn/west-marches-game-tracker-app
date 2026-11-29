"""Forms for mail app."""

from django import forms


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

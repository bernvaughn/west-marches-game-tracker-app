"""Sign-up form for people who join a club through an invite link."""

from django import forms
from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts.models import User
from accounts.passwords import PasswordHistoryValidator, save_password_history


class JoinSignUpForm(forms.Form):
    """Create an account from an invite link: email, display name, password twice."""

    email = forms.EmailField(
        max_length=254,
        widget=forms.EmailInput(attrs={"autocomplete": "email"}),
    )
    display_name = forms.CharField(
        max_length=100,
        widget=forms.TextInput(attrs={"autocomplete": "nickname"}),
    )
    password1 = forms.CharField(
        label="Password",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    password2 = forms.CharField(
        label="Password again",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.existing_user = None
        validators = [
            v
            for v in password_validation.get_default_password_validators()
            if not isinstance(v, PasswordHistoryValidator)
        ]
        self.fields["password1"].help_text = password_validation.password_validators_help_text_html(
            validators
        )

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip().lower()
        self.existing_user = User.objects.filter(email__iexact=email).first()
        return email

    def clean(self):
        cleaned_data = super().clean()
        password1 = cleaned_data.get("password1")
        password2 = cleaned_data.get("password2")

        if password1 and password2 and password1 != password2:
            self.add_error("password2", "The two passwords do not match.")

        if password1 and not self.errors.get("password1"):
            user = User(
                email=cleaned_data.get("email") or "",
                display_name=cleaned_data.get("display_name") or "",
            )
            try:
                password_validation.validate_password(password1, user=user)
            except ValidationError as exc:
                self.add_error("password2", exc.messages)
        return cleaned_data

    def save(self):
        """Create the user and record the password in history.

        Returns the new user, or None when the address already has an account.
        No error is added, so the reply is the same for any address.
        """
        if self.existing_user is not None:
            return None
        try:
            with transaction.atomic():
                user = User.objects.create_user(
                    self.cleaned_data["email"],
                    password=self.cleaned_data["password1"],
                    display_name=self.cleaned_data["display_name"],
                    email_unconfirmed_since=timezone.now(),
                )
                save_password_history(user, self.cleaned_data["password1"])
        except IntegrityError:
            self.existing_user = User.objects.filter(
                email__iexact=self.cleaned_data["email"]
            ).first()
            return None
        return user

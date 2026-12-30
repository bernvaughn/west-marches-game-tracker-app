"""Sign-up form for people who join a club through an invite link."""

from django import forms
from django.contrib.auth import password_validation
from django.contrib.auth.hashers import make_password
from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts.models import User
from accounts.passwords import (
    PasswordHistoryValidator,
    check_password_rules,
    password_rules,
    rules_failed_message,
    rules_html,
    save_password_history,
)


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
        self.validators = [
            v
            for v in password_validation.get_default_password_validators()
            if not isinstance(v, PasswordHistoryValidator)
        ]
        self.fields["password1"].help_text = rules_html(password_rules(None, self.validators)[0])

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
            rules, other_messages, failed = check_password_rules(password1, user, self.validators)
            # The bound field caches help_text, so set it where the template reads it.
            self["password1"].help_text = rules_html(rules)
            if failed:
                self.add_error("password2", rules_failed_message(other_messages))
        return cleaned_data

    def save(self):
        """Create the user and record the password in history.

        Returns the new user, or None when the address already has an account.
        No error is added, so the reply is the same for any address.
        """
        password = self.cleaned_data["password1"]
        if self.existing_user is not None:
            # Match account creation and password history so timing does not reveal an account.
            make_password(password)
            make_password(password)
            return None
        try:
            with transaction.atomic():
                user = User.objects.create_user(
                    self.cleaned_data["email"],
                    password=password,
                    display_name=self.cleaned_data["display_name"],
                    email_unconfirmed_since=timezone.now(),
                )
                save_password_history(user, password)
        except IntegrityError:
            # A duplicate insert already hashed the password. Match the history hash too.
            make_password(password)
            self.existing_user = User.objects.filter(
                email__iexact=self.cleaned_data["email"]
            ).first()
            return None
        return user

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import PasswordChangeView
from django.core.exceptions import PermissionDenied
from django.contrib import messages
from django.shortcuts import redirect, render

from mail.sign_in_links import send_password_reset_link

from ..forms.passwords import ClearFlagPasswordChangeForm
from ..models import Membership
from ..passwords import save_password_history, set_temporary_password
from .core import after_sign_in_url
from ..permissions import RESET_EMAIL, club_admin_required, password_reset_mode
from ..ratelimit import RateLimitMixin, rate_limit
from ..scoping import club_get_object_or_404
from ..signals import ADMIN_TEMPORARY, SELF_CHANGE, send_password_set


class ClearFlagPasswordChangeView(RateLimitMixin, PasswordChangeView):
    """Change the password, clear the forced-change flag, stay signed in."""

    form_class = ClearFlagPasswordChangeForm
    ratelimit_prefix = "password_change"
    ratelimit_limit = settings.RATELIMIT_PASSWORD_ATTEMPTS
    ratelimit_window = settings.RATELIMIT_PASSWORD_WINDOW
    ratelimit_count_methods = ("POST",)
    ratelimit_html_429 = True

    def form_valid(self, form):
        forced = form.user.must_change_password
        form.user.must_change_password = False
        # form.save() saves the user; the base view then refreshes the session hash.
        response = super().form_valid(form)
        save_password_history(form.user, form.cleaned_data["new_password1"])
        send_password_set(
            form.user,
            SELF_CHANGE,
            revoke_agents=bool(form.cleaned_data.get("revoke_agents", False)),
        )
        if forced:
            messages.success(self.request, "Your password is changed.")
            return redirect(after_sign_in_url(form.user))
        return response

    def dispatch(self, request, *args, **kwargs):
        # Use user ID as the rate limit key for authenticated users
        self.ratelimit_key_func = lambda req: (
            str(req.user.id) if req.user.is_authenticated else "anonymous"
        )
        return super().dispatch(request, *args, **kwargs)


password_change = login_required(ClearFlagPasswordChangeView.as_view())


@club_admin_required
@rate_limit(
    prefix="password_reset",
    limit=settings.RATELIMIT_PASSWORD_ATTEMPTS,
    window=settings.RATELIMIT_PASSWORD_WINDOW,
    key_func=lambda req, club_slug, membership_id: str(membership_id),
    count_methods=("POST",),
    html_429=True,
)
def reset_password(request, club_slug, membership_id):
    membership = club_get_object_or_404(
        request, Membership, pk=membership_id, deactivated_at__isnull=True
    )
    mode = password_reset_mode(request.user, membership.user)
    if mode is None:
        raise PermissionDenied
    if request.method == "POST" and mode == RESET_EMAIL:
        sent = send_password_reset_link(request, membership.user)
        return render(
            request,
            "accounts/passwords/reset_emailed.html",
            {"target": membership.user, "sent": sent},
        )
    if request.method == "POST":
        temp = set_temporary_password(membership.user)
        save_password_history(membership.user, temp)
        send_password_set(membership.user, ADMIN_TEMPORARY)
        response = render(
            request,
            "accounts/passwords/reset_done.html",
            {"temp_password": temp, "temp_user": membership.user},
        )
        response["Cache-Control"] = "no-store"
        return response
    return render(
        request,
        "accounts/passwords/reset_confirm.html",
        {"target": membership.user, "mode": mode},
    )

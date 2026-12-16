"""Send the Django admin login to the normal sign-in page."""

from django.contrib.auth.decorators import login_not_required
from django.contrib.auth.views import LoginView, redirect_to_login
from django.core.exceptions import PermissionDenied
from django.http import HttpResponseRedirect
from django.urls import reverse
from django.views.decorators.cache import never_cache


def use_site_login(site) -> None:
    """Replace ``site.login`` with a redirect to the ``login`` URL.

    The normal sign-in view has the per-IP and per-account limits. A safe
    ``next`` goes along; the default is the admin index. This view never
    signs anyone in. Guarded by a marker attribute so a urlconf reload does
    not wrap twice.
    """
    if getattr(site, "_uses_site_login", False):
        return

    @never_cache
    @login_not_required
    def login(request, extra_context=None):
        next_url = LoginView().get_redirect_url(request) or reverse(
            "admin:index", current_app=site.name
        )
        if site.has_permission(request):
            return HttpResponseRedirect(next_url)
        if request.user.is_authenticated:
            raise PermissionDenied
        return redirect_to_login(next_url, login_url=reverse("login"))

    site.login = login
    site._uses_site_login = True

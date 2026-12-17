from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, redirect_to_login
from django.core.cache import cache
from django.db.models import Count, prefetch_related_objects
from django.shortcuts import redirect, render
from django.utils.cache import patch_cache_control, patch_vary_headers
from django.utils.http import url_has_allowed_host_and_scheme

from player_characters.models import Character

from .. import invites
from ..context_processors import clubs as clubs_context
from ..forms.login import CaseInsensitiveEmailAuthenticationForm
from ..models import JoinRequest, Membership
from ..permissions import club_member_required, is_club_admin, is_game_master
from ..ratelimit import (
    RateLimitMixin,
    _build_429_response,
    count_in_window,
    get_client_ip,
    login_account_key,
    peek_window,
)
from ..recent_links import recent_links
from ..session_desk import build_session_desk
from .pins import home_context


class RateLimitedLoginView(RateLimitMixin, LoginView):
    """Login view with rate limiting.

    Only POST attempts count (ratelimit_count_methods = ("POST",)): repeatedly
    viewing the login form can no longer burn the per-IP allowance. On top of
    the per-IP limit, failed logins are counted per lower-cased email whatever
    the IP, so a guesser cannot spread attempts across IPs against one account.
    GET requests never touch either counter.
    """

    ratelimit_prefix = "login"
    ratelimit_limit = settings.RATELIMIT_LOGIN_ATTEMPTS
    ratelimit_window = settings.RATELIMIT_LOGIN_WINDOW
    ratelimit_count_methods = ("POST",)
    ratelimit_key_func = staticmethod(get_client_ip)
    ratelimit_html_429 = True
    template_name = "registration/login.html"
    authentication_form = CaseInsensitiveEmailAuthenticationForm

    def _account_attempts(self):
        return settings.RATELIMIT_LOGIN_ACCOUNT_ATTEMPTS

    def _account_window(self):
        return settings.RATELIMIT_LOGIN_ACCOUNT_WINDOW

    def post(self, request, *args, **kwargs):
        email = request.POST.get("username", "").strip().lower()
        if email:
            # Check before authentication: the reply does not depend on whether
            # the email exists, so it never reveals accounts.
            blocked, retry_after = peek_window(
                login_account_key(email), self._account_attempts(), self._account_window()
            )
            if blocked:
                return _build_429_response(
                    request, self._account_attempts(), 0, retry_after, html_429=True
                )
        return super().post(request, *args, **kwargs)

    def form_invalid(self, form):
        if "temporary_password_expired" in [
            e.code for e in form.errors.as_data().get("__all__", [])
        ]:
            # The password was right, so this is not a guess: do not count it.
            context = self.get_context_data(form=form)
            context["temporary_password_expired"] = True
            context["expired_email"] = form.cleaned_data.get("username", "")
            return self.render_to_response(context)
        # Count one failure for the email (wrong password, unknown email and
        # inactive users all fail form validation the same way).
        email = self.request.POST.get("username", "").strip().lower()
        if email:
            count_in_window(
                login_account_key(email), self._account_attempts(), self._account_window()
            )
        return super().form_invalid(form)

    def form_valid(self, form):
        # A correct login clears the account's failure counter.
        email = self.request.POST.get("username", "").strip().lower()
        if email:
            cache.delete(login_account_key(email))
        return super().form_valid(form)


rate_limited_login = RateLimitedLoginView.as_view()


def _no_shared_cache(response):
    """Keep a shared cache (Cloudflare) from storing a page that depends on the cookie."""
    patch_cache_control(response, private=True, no_store=True)
    patch_vary_headers(response, ["Cookie"])
    return response


def home(request):
    if not request.user.is_authenticated:
        if settings.DEMO_MODE:
            return redirect_to_login(request.get_full_path())
        response = render(request, "public/landing.html", {"demo_url": settings.DEMO_SITE_URL})
        return _no_shared_cache(response)
    ctx = clubs_context(request)
    clubs = list(ctx["user_clubs"])
    prefetch_related_objects(clubs, "owner", "demo_sandbox")  # for the plan badge
    ids = [c.id for c in clubs]
    mine, gms, players, chars = {}, {}, {}, {}
    if ids:
        for m in Membership.objects.filter(user=request.user, club_id__in=ids):
            mine[m.club_id] = m
        gm_qs = (
            Membership.objects.filter(club_id__in=ids, is_game_master=True)
            .select_related("user")
            .order_by("user__display_name")
        )
        for m in gm_qs:
            gms.setdefault(m.club.id, []).append(m.user.display_name or "Unnamed game master")
        counts = (
            Membership.objects.current()
            .filter(club_id__in=ids, is_game_master=False, is_club_admin=False)
            .values("club_id")
            .annotate(n=Count("id"))
        )
        players = {r["club_id"]: r["n"] for r in counts}
        char_qs = (
            Character.objects.filter(owner__user=request.user, club_id__in=ids)
            .only("id", "name", "club_id")
            .order_by("name")
        )
        for ch in char_qs:
            chars.setdefault(ch.club_id, []).append(ch.name)
    cards = []
    for club in clubs:
        m = mine.get(club.id)
        roles = []
        if m:
            if m.is_club_admin:
                roles.append("Club admin")
            if m.is_game_master:
                roles.append("Game master")
            if not roles:
                roles.append("Player")
        cards.append(
            {
                "club": club,
                "roles": roles,
                "gms": gms.get(club.id, []),
                "players": players.get(club.id, 0),
                "characters": chars.get(club.id, []),
            }
        )
    ctx["cards"] = cards
    invitations = []
    for o in invites.pending_for_user(request.user).select_related("created_by"):
        roles = []
        if o.is_club_admin:
            roles.append("Club admin")
        if o.is_game_master:
            roles.append("Game master")
        if not roles:
            roles.append("Player")
        invitations.append({"offer": o, "roles": roles})
    ctx["invitations"] = invitations
    ctx["waiting"] = (
        JoinRequest.objects.filter(
            user=request.user,
            source=JoinRequest.Source.LINK,
            status=JoinRequest.Status.PENDING,
            club__archived_at__isnull=True,
        )
        .select_related("club")
        .order_by("created_at")
    )
    return _no_shared_cache(render(request, "home.html", ctx))


@login_required
def donate(request):
    """Redirect to the configured donate URL if it's same-site."""
    from ..models import SiteSettings

    donate_url = SiteSettings.load().donate_url
    if donate_url and url_has_allowed_host_and_scheme(
        donate_url, allowed_hosts=settings.ALLOWED_HOSTS, require_https=True
    ):
        return redirect(donate_url)
    return redirect("home")


@club_member_required
def club_home(request, club_slug):
    club = request.club
    # Players go to dashboard, GMs/admins see navigation cards
    if not is_game_master(request.user, club) and not is_club_admin(request.user, club):
        return redirect("accounts:player_dashboard", club_slug=club.slug)
    session_desk = build_session_desk(request)
    return render(
        request,
        "club_home.html",
        {
            "session_desk": session_desk,
            "recent": recent_links(request),
            **home_context(request),
        },
    )

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, redirect_to_login
from django.core import signing
from django.db.models import Count, prefetch_related_objects
from django.shortcuts import redirect, render, resolve_url
from django.urls import reverse
from django.utils.cache import patch_cache_control, patch_vary_headers
from django.utils.crypto import constant_time_compare, salted_hmac

from player_characters.models import Character

from .. import invites
from ..context_processors import clubs as clubs_context
from ..forms.login import CaseInsensitiveEmailAuthenticationForm
from ..models import JoinRequest, Membership
from ..permissions import club_member_required, is_club_admin, is_game_master
from ..ratelimit import (
    RateLimitMixin,
    _build_429_response,
    client_limit_key,
    count_in_window,
    lockout_cache,
    login_account_key,
    login_device_key,
    peek_window,
)
from ..recent_links import recent_links
from ..session_desk import build_session_desk
from .pins import home_context

KNOWN_DEVICE_COOKIE = "known_device"
KNOWN_DEVICE_SALT = "accounts.known_device"
KNOWN_DEVICE_MAX_AGE = 180 * 24 * 3600
KNOWN_DEVICE_MAX_ACCOUNTS = 5


def _device_mark(user):
    """A mark bound to the user id and the password: it stops working on a password change."""
    value = f"{user.pk}:{user.get_session_auth_hash()}"
    return salted_hmac(KNOWN_DEVICE_SALT, value, algorithm="sha256").hexdigest()[:32]


def _read_known_devices(request):
    """Return the [user id, mark] pairs of a valid cookie, else an empty list."""
    raw = request.COOKIES.get(KNOWN_DEVICE_COOKIE)
    if not raw:
        return []
    try:
        data = signing.loads(raw, salt=KNOWN_DEVICE_SALT, max_age=KNOWN_DEVICE_MAX_AGE)
    except signing.BadSignature:
        return []
    if not isinstance(data, list):
        return []
    pairs = []
    for item in data[:KNOWN_DEVICE_MAX_ACCOUNTS]:
        if (
            isinstance(item, list)
            and len(item) == 2
            and isinstance(item[0], int)
            and not isinstance(item[0], bool)
            and isinstance(item[1], str)
        ):
            pairs.append([item[0], item[1]])
    return pairs


def _known_device_mark(request, email):
    """Return the mark when this device is known for the account of the email, else None."""
    pairs = _read_known_devices(request)
    if not pairs:
        return None
    user = (
        get_user_model()
        .objects.filter(pk__in=[p[0] for p in pairs], email__iexact=email, is_active=True)
        .first()
    )
    if user is None:
        return None
    expected = _device_mark(user)
    for user_id, mark in pairs:
        if user_id == user.pk and constant_time_compare(mark, expected):
            return expected
    return None


def set_known_device(request, response, user):
    pairs = [[user.pk, _device_mark(user)]]
    pairs += [p for p in _read_known_devices(request) if p[0] != user.pk]
    response.set_cookie(
        KNOWN_DEVICE_COOKIE,
        signing.dumps(pairs[:KNOWN_DEVICE_MAX_ACCOUNTS], salt=KNOWN_DEVICE_SALT, compress=True),
        max_age=KNOWN_DEVICE_MAX_AGE,
        path=reverse("login"),
        secure=settings.SESSION_COOKIE_SECURE,
        httponly=True,
        samesite="Lax",
    )


def _has_pending_picker_items(user):
    """True when the club picker shows an invitation or a waiting request for this person."""
    if invites.pending_for_user(user).exists():
        return True
    return JoinRequest.objects.filter(
        user=user,
        source=JoinRequest.Source.LINK,
        status=JoinRequest.Status.PENDING,
        club__archived_at__isnull=True,
    ).exists()


def _only_club_slug(user):
    """Return the slug of the one club this person should land in, else None."""
    slugs = list(
        Membership.objects.current()
        .filter(user=user, club__archived_at__isnull=True)
        .values_list("club__slug", flat=True)[:2]
    )
    if len(slugs) == 1 and not _has_pending_picker_items(user):
        return slugs[0]
    return None


def after_sign_in_url(user):
    """Return the club home for a person with exactly one club, else the usual page."""
    slug = _only_club_slug(user)
    if slug:
        return reverse("club_home", args=[slug])
    return resolve_url(settings.LOGIN_REDIRECT_URL)


class RateLimitedLoginView(RateLimitMixin, LoginView):
    """Login view with rate limiting.

    Only POST attempts count (ratelimit_count_methods = ("POST",)): repeatedly
    viewing the login form can no longer burn the per-IP allowance. On top of
    the per-IP limit, failed logins are counted per lower-cased email whatever
    the IP, so a guesser cannot spread attempts across IPs against one account.
    GET requests never touch either counter.

    A successful sign-in sets a signed known-device cookie. While an email is
    blocked, a device with a valid mark for that account may still try the
    password, within its own small limit. Every other request gets the 429.
    """

    ratelimit_prefix = "login"
    ratelimit_limit = settings.RATELIMIT_LOGIN_ATTEMPTS
    ratelimit_window = settings.RATELIMIT_LOGIN_WINDOW
    ratelimit_count_methods = ("POST",)
    ratelimit_key_func = staticmethod(client_limit_key)
    ratelimit_html_429 = True
    template_name = "registration/login.html"
    authentication_form = CaseInsensitiveEmailAuthenticationForm

    def get_default_redirect_url(self):
        """Send a person with exactly one club straight to it (a safe next still wins)."""
        return after_sign_in_url(self.request.user)

    def _account_attempts(self):
        return settings.RATELIMIT_LOGIN_ACCOUNT_ATTEMPTS

    def _account_window(self):
        return settings.RATELIMIT_LOGIN_ACCOUNT_WINDOW

    def _device_attempts(self):
        return settings.RATELIMIT_LOGIN_DEVICE_ATTEMPTS

    def _device_window(self):
        return settings.RATELIMIT_LOGIN_DEVICE_WINDOW

    def _device_may_try(self, request, email):
        """True when a known device may try a blocked email, counting the try."""
        mark = _known_device_mark(request, email)
        if not mark:
            return False
        allowed, _, _ = count_in_window(
            login_device_key(email, mark),
            self._device_attempts(),
            self._device_window(),
            store=lockout_cache(),
        )
        return allowed

    def post(self, request, *args, **kwargs):
        email = request.POST.get("username", "").strip().lower()
        if email:
            # Check before authentication: the reply does not depend on whether
            # the email exists, so it never reveals accounts.
            blocked, retry_after = peek_window(
                login_account_key(email),
                self._account_attempts(),
                self._account_window(),
                store=lockout_cache(),
            )
            if blocked and not self._device_may_try(request, email):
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
                login_account_key(email),
                self._account_attempts(),
                self._account_window(),
                store=lockout_cache(),
            )
        return super().form_invalid(form)

    def form_valid(self, form):
        # A correct login clears the account's failure counter.
        email = self.request.POST.get("username", "").strip().lower()
        if email:
            lockout_cache().delete(login_account_key(email))
        response = super().form_valid(form)
        set_known_device(self.request, response, form.get_user())
        return response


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
    slug = _only_club_slug(request.user)
    if slug:
        return _no_shared_cache(redirect("club_home", club_slug=slug))
    return your_clubs(request)


@login_required
def your_clubs(request):
    """Always show the list of clubs, invitations and waiting requests."""
    ctx = clubs_context(request)
    clubs = list(ctx["user_clubs"])
    prefetch_related_objects(clubs, "owner", "demo_sandbox")  # for the plan badge
    ids = [c.id for c in clubs]
    mine, gms, players, chars, admins = {}, {}, {}, {}, {}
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
        admin_counts = (
            Membership.objects.current()
            .filter(club_id__in=ids, is_club_admin=True)
            .values("club_id")
            .annotate(n=Count("id"))
        )
        admins = {r["club_id"]: r["n"] for r in admin_counts}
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
        leave_block = None
        if club.owner_id == request.user.pk:
            leave_block = "owner"
        elif m and m.is_club_admin and admins.get(club.id, 0) <= 1:
            leave_block = "last_admin"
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
                "leave_block": leave_block,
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
    from ..context_processors import valid_donate_url

    donate_url = valid_donate_url()
    if donate_url:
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

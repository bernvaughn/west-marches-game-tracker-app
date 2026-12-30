import hashlib
import json
from functools import wraps
from urllib.parse import urlsplit

from django.conf import settings
from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from oauth2_provider.exceptions import OAuthToolkitError
from oauth2_provider.models import get_application_model
from oauth2_provider.views import (
    AuthorizationView,
    DynamicClientRegistrationManagementView,
    DynamicClientRegistrationView,
    RevokeTokenView,
    TokenView,
)
from oauth2_provider.www_authenticate import build_bearer_challenge

from accounts.models import Club
from accounts.ratelimit import RateLimitMixin, client_limit_key, rate_limit
from agent_access.mcp.server import mcp_view
from config.csp import csp_with

from .forms import ConsentForm, bound_club_slug, validate_redirect_uris
from .tokens import create_connection, prepare_approval


def _get_bearer_token(request):
    """Extract bearer token from Authorization header.

    Returns the token text after 'Bearer ' (case-insensitive), or None if
    the header is absent, not a Bearer header, or the token is empty.
    Mirrors authenticate_bearer in agent_access/auth.py.
    """
    auth_header = request.headers.get("Authorization", "")
    if not auth_header:
        return None
    scheme, _, raw = auth_header.partition(" ")
    raw = raw.strip()
    if scheme.lower() != "bearer" or not raw:
        return None
    return raw


def _get_token_hash_key(request, *args, **kwargs):
    """Return SHA-256 hex digest of the bearer token for rate-limit key."""
    token = _get_bearer_token(request)
    if token is None:
        # This should not be called when no token, but return a placeholder
        return "no-token"
    return hashlib.sha256(token.encode()).hexdigest()


def _ip_key(request, *args, **kwargs):
    return client_limit_key(request)


def _mcp_limits(view):
    """Apply two rate limits to the MCP endpoint.

    Outer limit: IP-based (prefix 'mcp'), applies to all requests.
    Inner limit: token-hash-based (prefix 'mcp_token'), applies only when
    a Bearer token is present.
    """
    # Token limit (inner) - only applies when a Bearer token is present
    token_limited = rate_limit(
        prefix="mcp_token",
        limit=lambda: settings.RATELIMIT_MCP_ATTEMPTS,
        window=lambda: settings.RATELIMIT_MCP_WINDOW,
        key_func=_get_token_hash_key,
    )(view)

    # IP limit (outer) - applies to all requests
    ip_limited = rate_limit(
        prefix="mcp",
        limit=lambda: settings.RATELIMIT_MCP_ATTEMPTS,
        window=lambda: settings.RATELIMIT_MCP_WINDOW,
        key_func=_ip_key,
    )(token_limited)

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if _get_bearer_token(request) is not None:
            return ip_limited(request, *args, **kwargs)
        # No token: only IP limit applies
        ip_only_limited = rate_limit(
            prefix="mcp",
            limit=lambda: settings.RATELIMIT_MCP_ATTEMPTS,
            window=lambda: settings.RATELIMIT_MCP_WINDOW,
            key_func=_ip_key,
        )(view)
        return ip_only_limited(request, *args, **kwargs)

    return wrapper


class RateLimitedTokenView(RateLimitMixin, TokenView):
    """OAuth token endpoint with rate limiting (10 requests per minute per IP)."""

    ratelimit_prefix = "oauth_token"
    ratelimit_limit = settings.RATELIMIT_OAUTH_TOKEN_ATTEMPTS
    ratelimit_window = settings.RATELIMIT_OAUTH_TOKEN_WINDOW
    ratelimit_key_func = staticmethod(client_limit_key)


class RateLimitedRevokeTokenView(RateLimitMixin, RevokeTokenView):
    ratelimit_prefix = "oauth_revoke"
    ratelimit_limit = settings.RATELIMIT_OAUTH_REVOKE_ATTEMPTS
    ratelimit_window = settings.RATELIMIT_OAUTH_REVOKE_WINDOW
    ratelimit_key_func = staticmethod(client_limit_key)


def resource_metadata_path(club_slug=None):
    base = "/.well-known/oauth-protected-resource/mcp"
    return f"{base}/{club_slug}" if club_slug else base


CORS_HEADERS_BASE = {
    "Access-Control-Allow-Headers": (
        "Authorization, Content-Type, Mcp-Protocol-Version, Mcp-Session-Id, Accept"
    ),
    "Access-Control-Allow-Methods": "GET, POST, DELETE, OPTIONS",
    "Access-Control-Expose-Headers": "WWW-Authenticate, Mcp-Session-Id",
}


def _is_origin_allowed(origin: str) -> bool:
    """Check if the origin is in the allowed list."""
    allowed = getattr(settings, "CORS_ALLOWED_ORIGINS", [])
    return origin in allowed


def cors(view):
    """Let browser-based MCP clients (Inspector direct mode) reach the OAuth and MCP routes.
    Only allows origins configured in CORS_ALLOWED_ORIGINS setting.
    """

    @wraps(view)
    def wrapped(request, *args, **kwargs):
        origin = request.headers.get("Origin")
        allowed = origin and _is_origin_allowed(origin)

        if request.method == "OPTIONS":
            if not allowed:
                return HttpResponse(status=403)
            response = HttpResponse(status=204)
        else:
            response = view(request, *args, **kwargs)

        if allowed:
            response["Access-Control-Allow-Origin"] = origin
        for key, value in CORS_HEADERS_BASE.items():
            response[key] = value
        return response

    return wrapped


@csrf_exempt
@cors
@_mcp_limits
def mcp_entry(request, slug=None):
    response = mcp_view(request, club_slug=slug)
    if response.status_code == 401:
        url = request.build_absolute_uri(resource_metadata_path(slug))
        response["WWW-Authenticate"] = build_bearer_challenge(request, resource_metadata_url=url)
    return response


def _bad_metadata(description):
    return JsonResponse(
        {"error": "invalid_client_metadata", "error_description": description}, status=400
    )


def _check_client_metadata(request):
    """Return a 400 response when the body breaks the registration rules, else None."""
    try:
        data = json.loads(request.body or b"{}")
    except ValueError:
        return _bad_metadata("Body must be JSON.")
    if not isinstance(data, dict):
        return _bad_metadata("Body must be a JSON object.")
    if data.get("token_endpoint_auth_method") != "none":
        return _bad_metadata(
            "Only public clients are allowed: token_endpoint_auth_method must be none."
        )
    grants = data.get("grant_types", ["authorization_code"])
    if not isinstance(grants, list) or not set(grants) <= {
        "authorization_code",
        "refresh_token",
    }:
        return _bad_metadata("grant_types must be authorization_code and refresh_token only.")

    redirect_uris = data.get("redirect_uris", [])
    if not isinstance(redirect_uris, list):
        return _bad_metadata("redirect_uris must be an array.")
    redirect_errors = validate_redirect_uris(redirect_uris)
    if redirect_errors:
        return _bad_metadata("; ".join(redirect_errors))
    return None


class PublicClientRegistrationView(DynamicClientRegistrationView):
    """Dynamic client registration for public (no secret) clients only."""

    def post(self, request, *args, **kwargs):
        error = _check_client_metadata(request)
        if error is not None:
            return error
        return super().post(request, *args, **kwargs)


class PublicClientManagementView(DynamicClientRegistrationManagementView):
    """Client updates follow the same rules as registration."""

    def put(self, request, *args, **kwargs):
        error = _check_client_metadata(request)
        if error is not None:
            return error
        return super().put(request, *args, **kwargs)


DCR_RATELIMIT_LIMIT = 10
DCR_RATELIMIT_WINDOW = 3600


def _dcr_key_registration(request, *args, **kwargs):
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        return f"user:{user.pk}"
    return f"ip:{client_limit_key(request)}"


def _dcr_key_management(request, *args, client_id=None, **kwargs):
    owner_id = (
        get_application_model()
        .objects.filter(client_id=client_id)
        .values_list("user_id", flat=True)
        .first()
    )
    if owner_id:
        return f"user:{owner_id}"
    return f"ip:{client_limit_key(request)}"


def dcr_rate_limit(key_func):
    """10 changes per hour per person, shared by registration and client management."""
    return rate_limit(
        prefix="oauth_dcr",
        limit=DCR_RATELIMIT_LIMIT,
        window=DCR_RATELIMIT_WINDOW,
        key_func=key_func,
        count_methods=("POST", "PUT", "DELETE"),
    )


def _get_form_action_origin(request) -> str | None:
    """
    Get the origin of the validated redirect URI for the consent page CSP.

    Uses DOT's validate_authorization_request which validates the redirect_uri
    against the application's registered URIs. Returns the origin
    (scheme://host[:port]) if valid, None otherwise.
    """
    try:
        from oauth2_provider.views import AuthorizationView

        view = AuthorizationView()
        view.request = request
        _, credentials = view.validate_authorization_request(request)
    except OAuthToolkitError:
        # During POST re-render, validate_authorization_request may fail because
        # the request method is POST. Fall back to checking the redirect_uri
        # against the application's registered URIs.
        client_id = request.GET.get("client_id")
        if not client_id:
            return None
        application = get_application_model().objects.filter(client_id=client_id).first()
        if not application:
            return None

        redirect_uri = request.GET.get("redirect_uri")
        if not redirect_uri:
            # Use the application's default redirect URI
            redirect_uri = application.default_redirect_uri
        if not redirect_uri:
            return None

        # Check if this redirect_uri is allowed for this application
        if not application.redirect_uri_allowed(redirect_uri):
            return None

        credentials = {"redirect_uri": redirect_uri}

    redirect_uri = credentials.get("redirect_uri") if credentials else None
    if not redirect_uri:
        return None

    parsed = urlsplit(redirect_uri)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return None

    # Build origin: scheme://host[:port]
    # IPv6 addresses need brackets in the host
    host = parsed.hostname
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    port = f":{parsed.port}" if parsed.port else ""
    return f"{parsed.scheme}://{host}{port}"


class ConsentView(AuthorizationView):
    template_name = "agent_access/oauth/authorize.html"
    form_class = ConsentForm

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        kwargs["club_slug"] = self._bound_slug()
        return kwargs

    def _bound_slug(self):
        request = self.request
        if request.method == "POST":
            resources = request.POST.get("resource", "").split()
        else:
            resources = request.GET.getlist("resource")
        return bound_club_slug(request, resources)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        application = context.get("application")
        redirect_uri = context.get("redirect_uri") or self.request.GET.get("redirect_uri")
        if not redirect_uri and application is not None:
            redirect_uri = application.default_redirect_uri
        slug = self._bound_slug()
        if slug:
            context["bound_slug"] = slug
            context["bound_club"] = Club.objects.filter(slug=slug).first()
        context["redirect_host"] = urlsplit(redirect_uri or "").hostname or ""
        registrant = getattr(application, "user", None)
        if registrant is not None and registrant.pk != self.request.user.pk:
            context["registered_by"] = registrant.display_name or "another person"
        return context

    def get(self, request, *args, **kwargs):
        # A client must not skip the consent page: approving is what makes the connection.
        if "approval_prompt" in request.GET:
            request.GET = request.GET.copy()
            del request.GET["approval_prompt"]
        return super().get(request, *args, **kwargs)

    def render_to_response(self, context, **response_kwargs):
        """
        Add the redirect URI origin to form-action CSP for this response only.
        Applies to both GET and POST re-render (form_invalid) when status is 200.
        """
        response = super().render_to_response(context, **response_kwargs)
        # Only add the origin for successful consent form renders (200).
        # Error pages (400, etc.) should not get the extra origin.
        if response.status_code == 200:
            origin = _get_form_action_origin(self.request)
            if origin:
                response._csp_config = csp_with("form-action", origin)
        return response

    def form_valid(self, form):
        if not form.cleaned_data.get("allow"):
            return super().form_valid(form)
        application = (
            get_application_model().objects.filter(client_id=form.cleaned_data["client_id"]).first()
        )
        if application is None:
            return HttpResponse("Unknown client.", status=400, content_type="text/plain")
        user = self.request.user
        with transaction.atomic():
            prepare_approval(user, application)
            response = super().form_valid(form)
            if response.status_code != 302 or "code=" not in response.get("Location", ""):
                transaction.set_rollback(True)
                return response
            create_connection(user, form.cleaned_data["club"], application)
        return response

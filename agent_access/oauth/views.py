import json
from functools import wraps
from urllib.parse import urlsplit

from django.conf import settings
from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from oauth2_provider.exceptions import OAuthToolkitError
from oauth2_provider.models import get_application_model
from oauth2_provider.views import AuthorizationView, DynamicClientRegistrationView, TokenView
from oauth2_provider.www_authenticate import build_bearer_challenge

from accounts.ratelimit import RateLimitMixin, get_client_ip, rate_limit
from agent_access.mcp.server import mcp_view

from .forms import ConsentForm, validate_redirect_uris
from .tokens import create_connection, prepare_approval


def _get_connection_key(request, *args, **kwargs):
    """Extract connection identifier from Authorization header for MCP rate limiting."""
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        # Use a prefix of the token as the identifier
        return auth_header[7:57]  # First 50 chars of token
    return get_client_ip(request)


class RateLimitedTokenView(RateLimitMixin, TokenView):
    """OAuth token endpoint with rate limiting (10 requests per minute per IP)."""

    ratelimit_prefix = "oauth_token"
    ratelimit_limit = settings.RATELIMIT_OAUTH_TOKEN_ATTEMPTS
    ratelimit_window = settings.RATELIMIT_OAUTH_TOKEN_WINDOW
    ratelimit_key_func = staticmethod(get_client_ip)


RESOURCE_METADATA_PATH = "/.well-known/oauth-protected-resource/mcp"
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
@rate_limit(
    prefix="mcp",
    limit=settings.RATELIMIT_MCP_ATTEMPTS,
    window=settings.RATELIMIT_MCP_WINDOW,
    key_func=_get_connection_key,
)
def mcp_entry(request, *args, **kwargs):
    response = mcp_view(request, *args, **kwargs)
    if response.status_code == 401:
        url = request.build_absolute_uri(RESOURCE_METADATA_PATH)
        response["WWW-Authenticate"] = build_bearer_challenge(request, resource_metadata_url=url)
    return response


def _bad_metadata(description):
    return JsonResponse(
        {"error": "invalid_client_metadata", "error_description": description}, status=400
    )


class PublicClientRegistrationView(DynamicClientRegistrationView):
    """Dynamic client registration for public (no secret) clients only."""

    def post(self, request, *args, **kwargs):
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

        # Validate redirect URIs
        redirect_uris = data.get("redirect_uris", [])
        if not isinstance(redirect_uris, list):
            return _bad_metadata("redirect_uris must be an array.")
        redirect_errors = validate_redirect_uris(redirect_uris)
        if redirect_errors:
            return _bad_metadata("; ".join(redirect_errors))

        return super().post(request, *args, **kwargs)


def _get_form_action_origin(request) -> str | None:
    """
    Get the origin of the validated redirect URI for the consent page CSP.

    Uses DOT's validate_authorization_request which validates the redirect_uri
    against the application's registered URIs. Returns the origin
    (scheme://host[:port]) if valid, None otherwise.
    """
    try:
        _, credentials = request.oauth2_data if hasattr(request, "oauth2_data") else (None, None)
        if credentials is None:
            # The GET request hasn't been validated yet, or we're in a POST re-render
            # where oauth2_data isn't set. validate_authorization_request reads from
            # request.GET which is preserved in the form's action="".
            from oauth2_provider.views import AuthorizationView

            view = AuthorizationView()
            view.request = request
            _, credentials = view.validate_authorization_request(request)
    except OAuthToolkitError:
        # During POST re-render, validate_authorization_request may fail because
        # the request method is POST. Fall back to using the redirect_uri from
        # request.GET directly (it was already validated during the initial GET).
        redirect_uri = request.GET.get("redirect_uri")
        if not redirect_uri:
            return None
        # Validate the redirect_uri using our own validation
        from .forms import validate_redirect_uris

        errors = validate_redirect_uris([redirect_uri])
        if errors:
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
        return kwargs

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
                response._csp_update = {"form-action": origin}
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

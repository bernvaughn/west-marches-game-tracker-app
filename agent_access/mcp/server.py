"""The single MCP server, mounted in one Django view at /mcp and at /mcp/<club-slug>.

On /mcp/<club-slug> only a token of that club works.

Stateless JSON mode: every request is self-contained, so no session state is shared
between threads. Tool bodies are plain sync functions that run on the request thread.
"""

import functools
import inspect
import json
import logging
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any

from asgiref.sync import async_to_sync, sync_to_async
from django.conf import settings
from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from pydantic import ConfigDict

from agent_access.auth import authenticate_bearer
from agent_access.site_tokens import audit_call, authenticate_site_token

logger = logging.getLogger(__name__)

__all__ = [
    "AgentContext",
    "ToolError",
    "agent_tool",
    "get_agent_context",
    "mcp_view",
    "server",
    "TOOL_FEATURES",
    "GUEST_TOOLS",
    "tool_refusal",
]

# Tool name -> feature key (or None when the tool is always on).
# The call-time gate in agent_tool refuses a call when the tool's feature
# is off for the calling club. describe_mcp reads this dict to filter tools.
TOOL_FEATURES: dict[str, str | None] = {}

# The only tools a guest GM's connection may use.
GUEST_TOOLS = frozenset(
    {"whoami", "describe_mcp", "get_session", "propose_session_update", "withdraw_session_update"}
)

server = MCPServer(
    "west-marches",
    instructions=(
        "Tools for one Downtime Market club. You can look up characters and items and propose "
        "changes. Nothing you propose changes a balance until a game master confirms it. "
        "Call describe_mcp with no arguments for a short index. Then call "
        "describe_mcp(topic=...) or describe_mcp(tool=...) for the rest."
    ),
)


@dataclass(frozen=True)
class AgentContext:
    connection: Any
    user: Any
    club: Any
    guest_table_ids: frozenset[int] | None = None
    guest_session_ids: frozenset[int] = frozenset()


def tool_refusal(ctx, name: str, arguments: dict | None = None) -> str | None:
    """Return a plain sentence when this connection may not call the tool, else None."""
    feature = TOOL_FEATURES.get(name)
    if feature is not None:
        from agent_access.change_kinds import feature_off_message

        message = feature_off_message(ctx.club, feature)
        if message is not None:
            return message
    if getattr(ctx, "guest_table_ids", None) is None:
        return None
    if name not in GUEST_TOOLS:
        return (
            "A guest GM's connection can only use whoami, describe_mcp, get_session, "
            "propose_session_update and withdraw_session_update."
        )
    if arguments is None:
        return None
    if name in ("get_session", "propose_session_update"):
        if arguments.get("session_id") not in ctx.guest_session_ids:
            return "A guest GM's connection can only reach the session of their own table."
    table_id = arguments.get("table_id")
    if name == "propose_session_update" and table_id is not None:
        if table_id not in ctx.guest_table_ids:
            return "A guest GM's connection can only propose an update for their own table."
    return None


_current: ContextVar[Any] = ContextVar("agent_context")


def get_agent_context() -> AgentContext:
    return _current.get()


def _make_strict(tool) -> None:
    """Let unknown arguments reach the wrapper as `_unknown_args`, so it can refuse them."""
    base = tool.fn_metadata.arg_model

    class StrictArgModel(base):
        model_config = ConfigDict(extra="allow")

        def model_dump_one_level(self):
            data = super().model_dump_one_level()
            if self.model_extra:
                data["_unknown_args"] = sorted(self.model_extra)
            return data

    tool.fn_metadata.arg_model = StrictArgModel
    tool.parameters["additionalProperties"] = False


def agent_tool(
    fn=None,
    *,
    read_only: bool = False,
    feature: str | None = None,
    structured: bool = True,
    strict_args: bool = False,
):
    """Register `fn(ctx, **args)` as an MCP tool. Returns `fn` so tests can call it directly.

    `fn` is a sync function. Its first argument is the AgentContext; the client never sees it.
    The tool name is the function name and the description is the docstring.

    Annotate the return type as `dict[str, Any]` (or a pydantic model, or
    `list[dict[str, Any]]`). A bare `-> dict` gives the client no `structuredContent`.
    Raise `ToolError("message")` for an error the agent should read.

    `read_only`: when True, the tool is annotated with `readOnlyHint=true`,
    `destructiveHint=false`, `openWorldHint=false`. Default is False (write tool).
    A bare `@agent_tool` is a WRITE tool; opt in to `read_only=True` for reads.

    `feature`: optional feature key this tool belongs to. When the feature is
    off for the calling club, calling the tool raises `ToolError` naming the
    feature. None means the tool is always on (characters, inventory,
    catalogue, describe_mcp, ...).

    `structured`: when False, the tool sends its result once, as one compact JSON text
    block, with no `outputSchema` and no `structuredContent`.

    `strict_args`: when True, an unknown top-level argument is refused with a message that
    lists the allowed arguments. By default the SDK drops unknown arguments without a word.
    """

    def decorator(fn):
        signature = inspect.signature(fn)
        params = list(signature.parameters.values())[1:]
        TOOL_FEATURES[fn.__name__] = feature

        def run_with_feature_gate(ctx, unknown=(), **kwargs):
            """Sync body: gate the call on the feature toggle before running fn."""
            if not isinstance(ctx, AgentContext):
                raise ToolError("This token cannot call this tool.")
            message = tool_refusal(ctx, fn.__name__, kwargs)
            if message is not None:
                raise ToolError(message)
            if unknown:
                allowed = ", ".join(p.name for p in params if p.name != "mcp_ctx")
                noun = "arguments" if len(unknown) > 1 else "argument"
                raise ToolError(
                    f"Unknown {noun} {', '.join(unknown)}. Allowed arguments: {allowed}."
                )
            return fn(ctx, **kwargs)

        async def wrapper(**kwargs):
            unknown = kwargs.pop("_unknown_args", ())
            result = await sync_to_async(run_with_feature_gate)(
                get_agent_context(), unknown, **kwargs
            )
            if structured:
                return result
            return json.dumps(result, separators=(",", ":"), ensure_ascii=False, default=str)

        functools.update_wrapper(wrapper, fn)
        del wrapper.__wrapped__  # keep the SDK from reading fn's signature (it has ctx)
        wrapper.__signature__ = signature.replace(parameters=params)
        wrapper.__annotations__ = {k: v for k, v in fn.__annotations__.items() if k != "ctx"}
        annotations = ToolAnnotations(
            read_only_hint=read_only,
            destructive_hint=False,
            open_world_hint=False,
        )
        server.add_tool(
            wrapper,
            name=fn.__name__,
            description=inspect.getdoc(fn),
            annotations=annotations,
            structured_output=structured,
        )
        if strict_args:
            _make_strict(server._tool_manager.get_tool(fn.__name__))
        return fn

    if fn is None:
        return decorator
    return decorator(fn)


def _ability_rules(club) -> dict[str, Any]:
    """The club's ability score rules, read only. Never writes a row."""
    from character_build import ability_scores
    from core import dice

    rules = ability_scores.rules_for(club)
    try:
        words = dice.describe(rules.roll_formula)
    except dice.FormulaError:
        words = ""
    return {
        "roll_on": rules.roll_on,
        "array_on": rules.array_on,
        "point_buy_on": rules.point_buy_on,
        "free_on": rules.free_on,
        "point_buy_budget": rules.point_buy_budget,
        "roll_formula": rules.roll_formula,
        "roll_formula_words": words,
    }


@agent_tool(read_only=True)
def whoami(ctx: AgentContext) -> dict[str, Any]:
    """Say which club, user and connection this agent is acting for.

    Also returns `app_version` and `ability_rules`. Call the changelog tool to see what is new.
    """
    return {
        "club": ctx.club.name,
        "club_slug": ctx.club.slug,
        "user": ctx.user.display_name,
        "connection": ctx.connection.label,
        "app_version": settings.APP_VERSION or None,
        "changelog_tool": "list_changelog",
        "ability_rules": _ability_rules(ctx.club),
    }


def _new_session_manager(srv):
    # `_lowlevel_server` is private SDK API. This is the one place that touches it.
    # A manager's run() works once per instance, so build a fresh one per request.
    return StreamableHTTPSessionManager(
        app=srv._lowlevel_server,
        json_response=True,
        stateless=True,
        security_settings=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )


async def _run_asgi(scope, body, srv=None):
    manager = _new_session_manager(srv or server)
    messages = []
    sent_body = False

    async def receive():
        nonlocal sent_body
        if sent_body:
            return {"type": "http.disconnect"}
        sent_body = True
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(message):
        messages.append(message)

    async with manager.run():
        await manager.handle_request(scope, receive, send)
    return messages


def _unauthorized():
    response = JsonResponse({"error": "invalid_token"}, status=401)
    response["WWW-Authenticate"] = "Bearer"
    return response


def _rpc_messages(body):
    try:
        payload = json.loads(body or b"")
    except ValueError:
        payload = None
    messages = payload if isinstance(payload, list) else [payload]
    return messages or [None]


def _rpc_names(body):
    """Return (method, tool, id) of the first JSON-RPC message. Tool is set for tools/call."""
    message = _rpc_messages(body)[0]
    if not isinstance(message, dict):
        return "", "", None
    method = str(message.get("method") or "")[:100]
    params = message.get("params")
    tool = ""
    if method == "tools/call" and isinstance(params, dict):
        tool = str(params.get("name") or "")[:100]
    rpc_id = message.get("id")
    return method, tool, rpc_id if isinstance(rpc_id, (str, int)) else None


def _rpc_error(status, rpc_id, code, message, data=None):
    error = {"code": code, "message": message}
    if data is not None:
        error["data"] = data
    return JsonResponse({"jsonrpc": "2.0", "id": rpc_id, "error": error}, status=status)


def _audit_site_calls(site_token, body):
    """Write one call audit row per JSON-RPC message. A bad body gets one row, tool empty."""
    for message in _rpc_messages(body):
        tool = ""
        if isinstance(message, dict):
            params = message.get("params")
            method = message.get("method")
            if method == "tools/call" and isinstance(params, dict):
                tool = str(params.get("name") or "")
            else:
                tool = str(method or "")
        audit_call(site_token, tool[:100])


@csrf_exempt
def mcp_view(request, club_slug=None):
    if request.method != "POST":
        response = HttpResponse(status=405)
        response["Allow"] = "POST"
        return response
    header = request.headers.get("Authorization") or ""
    scheme, _, raw = header.partition(" ")
    site_token = (
        authenticate_site_token(raw.strip()) if scheme.lower() == "bearer" and raw else None
    )
    if site_token is not None:
        if club_slug is not None:
            return _unauthorized()
        from .site_server import SiteContext, site_server

        context, srv = SiteContext(token=site_token, user=site_token.created_by), site_server
        _audit_site_calls(site_token, request.body)
    else:
        connection = authenticate_bearer(header)
        if connection is None:
            return _unauthorized()
        if club_slug is not None and connection.club.slug != club_slug:
            return _unauthorized()
        tables = getattr(connection, "guest_tables", None)
        context = AgentContext(
            connection=connection,
            user=connection.user,
            club=connection.club,
            guest_table_ids=None if tables is None else frozenset(t.pk for t in tables),
            guest_session_ids=frozenset(t.session_id for t in tables or []),
        )
        srv = server
    for message in _rpc_messages(request.body):
        if isinstance(message, dict) and message.get("method") == "subscriptions/listen":
            _, _, rpc_id = _rpc_names(request.body)
            return _rpc_error(
                404,
                rpc_id,
                -32601,
                "This server does not support subscriptions/listen.",
                "subscriptions/listen",
            )
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": request.scheme,
        "path": "/",
        "raw_path": b"/",
        "query_string": b"",
        "headers": [
            (k.lower().encode("latin-1"), v.encode("latin-1")) for k, v in request.headers.items()
        ],
        "server": ("localhost", 80),
        "client": None,
    }
    token = _current.set(context)
    try:
        messages = async_to_sync(_run_asgi)(scope, request.body, srv)
    finally:
        _current.reset(token)
    if not any(m["type"] == "http.response.start" for m in messages):
        method, tool, rpc_id = _rpc_names(request.body)
        logger.warning("MCP call got no response: method %s, tool %s", method, tool or "-")
        from accounts.error_reports import file_empty_mcp_response

        file_empty_mcp_response(
            request,
            club=context.club if isinstance(context, AgentContext) else None,
            method=method,
            tool=tool,
        )
        return _rpc_error(
            500,
            rpc_id,
            -32603,
            "The server sent no answer to this call. The site admins have a report of it.",
        )
    status, headers, body = 500, [], b""
    for message in messages:
        if message["type"] == "http.response.start":
            status, headers = message["status"], message.get("headers", [])
        elif message["type"] == "http.response.body":
            body += message.get("body", b"")
    response = HttpResponse(body, status=status)
    for key, value in headers:
        if key.lower() != b"content-length":
            response[key.decode("latin-1")] = value.decode("latin-1")
    return response


from . import (  # noqa: E402,F401
    site_server,
    tools_batches,
    tools_bundles,
    tools_changelog,
    tools_changes,
    tools_character_build,
    tools_character_options,
    tools_characters,
    tools_describe,
    tools_downtime,
    tools_effect_gaps,
    tools_enchanted_items,
    tools_enchantment_changes,
    tools_enchantments,
    tools_enchantments_read,
    tools_features,
    tools_goals,
    tools_items,
    tools_lookup,
    tools_map,
    tools_map_locations,
    tools_option_features,
    tools_parcels,
    tools_pending,
    tools_play_copies,
    tools_preview,
    tools_quests,
    tools_rotations,
    tools_session_update,
    tools_sessions,
    tools_shops,
    tools_site_feedback,
    tools_site_feedback_admin,
    tools_spells,
    tools_starting_background,
    tools_starting_class,
    tools_starting_level,
    tools_starting_magic,
    tools_starting_read,
    tools_subclasses_feats,
    tools_terrain_changes,
    tools_validate,
)

"""Agent tool: report_to_site_admins.

Writes a SiteFeedback record (the same model the footer form uses) with
source="agent". Shares the form's 2000-character limit and its rate limit
of 10 per hour per user (same accounts.ratelimit prefix and key).

Routing rule (shared with all tools):
Needs the app's code to change (a bug, a new field, a new option, a change to
a screen or an MCP tool) -> report_to_site_admins.
propose_feature_request is only for what this club's admins can decide or do
with the app as it is (loot, rulings, content).
Example report_to_site_admins:
"Add a per-option hidden flag to container slots."
Example propose_feature_request:
"Ask the club admins to add a Cloak of Elvenkind to the loot table."
"""

from typing import Any

from django.db import transaction
from mcp.server.mcpserver import Context

from accounts.models import SiteFeedback
from accounts.ratelimit import check_rate_limit, get_rate_limit_key
from accounts.views.feedback import FEEDBACK_LIMIT, FEEDBACK_RATE_PREFIX, FEEDBACK_WINDOW
from agent_access.mcp.limits import MAX_IDEMPOTENCY_KEY
from agent_access.models import TokenAuditLog

from .server import ToolError, agent_tool


@agent_tool
def report_to_site_admins(
    ctx: Context,
    kind: str = "",
    text: str = "",
    related_tool: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Report an app bug or idea to the site admins.

    This goes to the site admins, not to your club's admins. Anything that needs
    the app's code to change (a bug, a new field, a new option, a change to a
    screen or an MCP tool) goes to report_to_site_admins.
    propose_feature_request is only for what this club's admins can decide or
    do with the app as it is (loot, rulings, content).
    Example: "Add a per-option hidden flag to container slots."

    `kind`: required, "bug" or "feature".
    `text`: required, the report body (max 2000 characters).
    `related_tool`: optional, the MCP tool name this relates to (max 100 chars).
    `idempotency_key`: optional key; repeating it returns the existing report.

    The report is sent at once (not propose-and-confirm) and writes an audit
    log line. Limits: 2000 chars, 10 per hour shared with the footer form.
    Repeating the same open text returns the existing report with created: false.
    """
    # Validate kind
    valid_kinds = {c[0] for c in SiteFeedback.Kind.choices}
    kind = (kind or "").strip()
    if kind not in valid_kinds:
        raise ToolError(f"kind must be one of: {', '.join(sorted(valid_kinds))}.")

    # Validate text
    text = (text or "").strip()
    if not text:
        raise ToolError("text is required.")

    # Get the form's max_length for body (2000)
    from accounts.forms.feedback import FeedbackForm

    max_body = FeedbackForm.base_fields["body"].max_length
    if len(text) > max_body:
        raise ToolError(f"text must be at most {max_body} characters.")

    # Validate related_tool
    related_tool = (related_tool or "").strip()
    if len(related_tool) > 100:
        raise ToolError("related_tool must be at most 100 characters.")

    # Validate idempotency_key
    if idempotency_key and len(idempotency_key) > MAX_IDEMPOTENCY_KEY:
        raise ToolError(f"idempotency_key must be at most {MAX_IDEMPOTENCY_KEY} characters.")

    user = ctx.user
    club = ctx.club
    connection = ctx.connection

    # Build the body: "Tool: {related_tool}\n{text}" if related_tool is set
    body = f"Tool: {related_tool}\n{text}" if related_tool else text

    with transaction.atomic():
        # 1. Idempotency key: find TokenAuditLog with matching key and site_feedback_id
        if idempotency_key:
            audit = (
                TokenAuditLog.objects.filter(
                    connection=connection,
                    metadata__idempotency_key=idempotency_key,
                    metadata__has_key="site_feedback_id",
                )
                .order_by("-timestamp")
                .first()
            )
            if audit and audit.metadata.get("site_feedback_id"):
                sf_id = audit.metadata["site_feedback_id"]
                try:
                    existing = SiteFeedback.objects.get(pk=sf_id)
                    return {
                        "site_feedback_id": existing.pk,
                        "kind": existing.kind,
                        "status": existing.status,
                        "source": existing.source,
                        "body": existing.body,
                        "created": False,
                        "created_at": existing.created.isoformat(),
                    }
                except SiteFeedback.DoesNotExist:
                    pass  # fall through to create new

        # 2. Same user, status open, body case-insensitive match (any source)
        existing = SiteFeedback.objects.filter(
            user=user,
            status=SiteFeedback.Status.OPEN,
            body__iexact=body,
        ).first()
        if existing:
            return {
                "site_feedback_id": existing.pk,
                "kind": existing.kind,
                "status": existing.status,
                "source": existing.source,
                "body": existing.body,
                "created": False,
                "created_at": existing.created.isoformat(),
            }

        # 3. Rate limit: same prefix/key/window as the form
        rate_key = get_rate_limit_key(FEEDBACK_RATE_PREFIX, str(user.id), FEEDBACK_WINDOW)
        allowed, remaining, retry_after = check_rate_limit(
            rate_key, FEEDBACK_LIMIT, FEEDBACK_WINDOW
        )
        if not allowed:
            minutes = (retry_after + 59) // 60
            msg = f"Too many reports. Try again in {minutes} minute"
            if minutes != 1:
                msg += "s"
            msg += "."
            raise ToolError(msg)

        # 4. Create the SiteFeedback
        feedback = SiteFeedback.objects.create(
            user=user,
            club=club,
            kind=kind,
            body=body,
            page_url="",
            source=SiteFeedback.Source.AGENT,
        )

        # 5. Audit log entry
        TokenAuditLog.objects.create(
            connection=connection,
            user=user,
            club=club,
            action=TokenAuditLog.Action.FEATURE_REQUEST,
            metadata={
                "site_feedback_id": feedback.pk,
                "report_kind": kind,
                "related_tool": related_tool,
                "idempotency_key": idempotency_key,
                "target": f"accounts.sitefeedback:{feedback.pk}",
            },
        )

    return {
        "site_feedback_id": feedback.pk,
        "kind": feedback.kind,
        "status": feedback.status,
        "source": feedback.source,
        "body": feedback.body,
        "created": True,
        "created_at": feedback.created.isoformat(),
    }

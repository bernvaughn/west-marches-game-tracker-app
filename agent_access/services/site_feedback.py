"""Service functions for forwarding club proposals to site admins."""

from django.db import transaction
from django.urls import reverse

from accounts.models import SiteFeedback
from accounts.ratelimit import check_rate_limit, get_rate_limit_key
from accounts.views.feedback import FEEDBACK_LIMIT, FEEDBACK_RATE_PREFIX, FEEDBACK_WINDOW
from agent_access.models import ProposedChange, TokenAuditLog


class NotForwardable(Exception):
    """Raised when a proposal cannot be forwarded to site admins."""

    pass


class AlreadySent(Exception):
    """Raised when a proposal has already been forwarded."""

    def __init__(self, sent_at):
        self.sent_at = sent_at
        super().__init__(f"Already sent to site admins on {sent_at}")


class RateLimited(Exception):
    """Raised when the user has hit the rate limit."""

    def __init__(self, minutes):
        self.minutes = minutes
        super().__init__(f"Try again in {minutes} minute{'s' if minutes != 1 else ''}.")


def forward_to_site_admins(change: ProposedChange, user) -> SiteFeedback:
    """Forward a feature_request proposal to site admins.

    Creates a SiteFeedback row with kind "feature", source "agent", the club,
    the admin who sent it, and the proposal text and note.

    Args:
        change: The ProposedChange to forward (must be kind "feature_request",
                no parent).
        user: The club admin user who is forwarding.

    Returns:
        The created SiteFeedback instance.

    Raises:
        NotForwardable: If kind != "feature_request" or parent_id is set.
        AlreadySent: If already forwarded (site_feedback_sent_at is set).
        RateLimited: If the user has hit the rate limit (shared with footer form).
    """
    # Check if forwardable (before rate limit to not consume a slot)
    if change.kind != "feature_request" or change.parent_id is not None:
        raise NotForwardable("Only top-level feature_request proposals can be forwarded.")

    # Refresh to get latest site_feedback_sent_at from database
    # (in case the same change object was already forwarded in a previous call)
    change.refresh_from_db()
    if change.site_feedback_sent_at is not None:
        raise AlreadySent(change.site_feedback_sent_at)

    # Rate limit: same prefix/key/window as the form and report_to_site_admins tool
    rate_key = get_rate_limit_key(FEEDBACK_RATE_PREFIX, str(user.id), FEEDBACK_WINDOW)
    allowed, remaining, retry_after = check_rate_limit(rate_key, FEEDBACK_LIMIT, FEEDBACK_WINDOW)
    if not allowed:
        minutes = (retry_after + 59) // 60
        raise RateLimited(minutes)

    # Build the body text
    effective_payload = change.effective_payload
    text = effective_payload.get("text", "").strip()

    parts = [text]

    if change.note:
        parts.append(f"Note: {change.note}")

    related_tool = effective_payload.get("related_tool", "").strip()
    if related_tool:
        parts.append(f"Related tool: {related_tool}")

    # Footer with link to proposal
    review_path = reverse(
        "agent_access:change_detail",
        kwargs={"club_slug": change.club.slug, "pk": change.pk},
    )
    footer = f"Forwarded from club proposal #{change.pk}: {review_path}"
    parts.append(footer)

    body = "\n\n".join(parts)

    # Cap at FeedbackForm's max_length (2000)
    from accounts.forms.feedback import FeedbackForm

    max_body = FeedbackForm.base_fields["body"].max_length
    if len(body) > max_body:
        # Truncate the text part, keep the footer link
        # We need space for: truncated + "\n\n" + footer = max_body
        # So truncated max length = max_body - len(footer) - 2
        available = max_body - len(footer) - 2
        if available > 0:
            truncated = "\n\n".join(parts[:-1])  # everything except footer
            if len(truncated) > available:
                # Reserve 3 chars for "..."
                truncated = truncated[: max(0, available - 3)].rstrip() + "..."
            body = truncated + "\n\n" + footer
        else:
            # Footer alone is too long (shouldn't happen), just truncate it
            body = body[:max_body]

    with transaction.atomic():
        # Lock the change row to avoid race conditions
        change = ProposedChange.objects.select_for_update().get(pk=change.pk)

        # Double-check already sent after locking
        if change.site_feedback_sent_at is not None:
            raise AlreadySent(change.site_feedback_sent_at)

        # Create SiteFeedback
        feedback = SiteFeedback.objects.create(
            user=user,
            club=change.club,
            kind=SiteFeedback.Kind.FEATURE,
            body=body,
            page_url=review_path,
            source=SiteFeedback.Source.AGENT,
        )

        # Update the change
        change.site_feedback = feedback
        change.site_feedback_sent_at = feedback.created
        change.save(update_fields=["site_feedback", "site_feedback_sent_at"])

        # Write audit log (same action as the tool uses)
        TokenAuditLog.objects.create(
            connection=change.connection,
            user=user,
            club=change.club,
            action=TokenAuditLog.Action.FEATURE_REQUEST,
            metadata={
                "site_feedback_id": feedback.pk,
                "forwarded_from_proposed_change": change.pk,
                "target": f"accounts.sitefeedback:{feedback.pk}",
            },
        )

    return feedback

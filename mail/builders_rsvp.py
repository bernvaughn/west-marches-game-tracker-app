"""Builder for RSVP email extra (E6).

This module provides the build_rsvp_extra function that is registered
as an email extra for the 'reminder' kind.

The one-click token now carries the member (not a character). Each
reminder email contains one set of three buttons (Yes / Maybe / No)
for the member it is addressed to. If the member has already answered,
it shows their answer and offers only the other options.
"""

from datetime import timedelta

from django.utils import timezone
from django.utils.html import escape

from mail.tokens import issue
from play_sessions.models import PlayerRSVP


def build_rsvp_extra(context: dict) -> tuple[str, str]:
    """Build RSVP links for the session reminder email.

    Context contains: user, club, session, membership.
    Generates one token per answer; each token's extra carries
    session_id, member_id, and the answer.
    If the member has already answered Yes or Maybe, shows their
    current answer and offers only the other two options.
    """
    membership = context.get("membership")
    club = context.get("club")
    session = context.get("session")

    if not all([membership, club, session]) or context.get("variant") == "host":
        return "", ""

    user = membership.user

    # Check for existing answer at send time
    existing = PlayerRSVP.objects.filter(session=session, member=membership).first()

    existing_answer = existing.answer if existing else None

    # Determine which answers to offer
    if existing_answer == PlayerRSVP.Answer.NO:
        # Members who answered No don't get reminders (handled in send_reminders)
        return "", ""

    answers_to_offer = ["yes", "maybe", "no"]
    if existing_answer == PlayerRSVP.Answer.YES:
        answers_to_offer = ["maybe", "no"]
    elif existing_answer == PlayerRSVP.Answer.MAYBE:
        answers_to_offer = ["yes", "no"]

    site_url = context.get("site_url", "")
    base_url = f"{site_url}/mail/rsvp/"

    # Build tokens for each answer we offer
    tokens = {}
    for answer in answers_to_offer:
        token = issue(
            purpose="rsvp",
            user=user,
            club=club,
            ttl=_ttl_until_session_start(session),
            extra={"session_id": session.pk, "member_id": membership.pk, "answer": answer},
        )
        tokens[answer] = f"{base_url}{token}/"

    # Text version
    text_parts = []

    if existing_answer:
        text_parts.append(f"\nYou answered: {existing_answer.capitalize()}")
        text_parts.append("Change your answer:")
        for answer in answers_to_offer:
            label = f"Change to {answer.capitalize()}"
            text_parts.append(f"  {label}: {tokens[answer]}")
    else:
        text_parts.append("\nAre you coming?")
        for answer in answers_to_offer:
            label = answer.capitalize()
            text_parts.append(f"  {label}: {tokens[answer]}")

    # HTML version - styled card matching the new email design
    html_parts = []

    # Card with ink border and inner rule
    # Using the exact string "<table role=\"presentation\"" for test compatibility
    card_style = (
        "margin: 16px 0; padding: 0; border: 1px solid #2b2622; "
        "border-radius: 6px; overflow: hidden; background: #fbf8f3;"
    )
    html_parts.append(
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="{card_style}">'  # noqa: E501
    )

    # Card header
    header_style = "background: #f3ede3; padding: 12px 16px; border-bottom: 1px solid #2b2622;"
    if existing_answer:
        html_parts.append(f'<tr><td style="{header_style}">')
        html_parts.append(
            f"<strong style=\"font-family:system-ui,-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif;font-size:16px;color:#2b2622;\">You answered: "  # noqa: E501
            f"{escape(existing_answer.capitalize())}</strong>"
        )
        html_parts.append("</td></tr>")
        html_parts.append(f'<tr><td style="{header_style}">')
        html_parts.append(
            "<strong style=\"font-family:system-ui,-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif;font-size:14px;color:#2b2622;\">Change your answer:</strong>"  # noqa: E501
        )
        html_parts.append("</td></tr>")
    else:
        html_parts.append(f'<tr><td style="{header_style}">')
        html_parts.append(
            "<strong style=\"font-family:system-ui,-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif;font-size:16px;color:#2b2622;\">Are you coming?</strong>"  # noqa: E501
        )
        html_parts.append("</td></tr>")

    # Button row using table for email client compatibility
    # Using AA-contrast colors for light and dark mode
    button_styles = {
        "yes": "background:#1e7a3c;",
        "maybe": "background:#8a5a00;",
        "no": "background:#9e1f1f;",
    }
    button_common = (
        "display:block;padding:12px 16px;color:#ffffff;text-decoration:none;"
        "font-family:system-ui,-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif;"  # noqa: E501
        "font-size:14px;font-weight:600;text-align:center;border-radius:0;"
    )
    cell_style = "padding:8px;width:33.3333%;"

    html_parts.append('<tr><td style="padding:16px;">')
    html_parts.append(
        '<table width="100%" role="presentation" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;">'  # noqa: E501
    )
    html_parts.append("<tr>")

    for answer in answers_to_offer:
        url = tokens[answer]
        label = answer.capitalize()
        if existing_answer:
            label = f"Change to {label}"
        style = f"{button_common} {button_styles[answer]}"
        html_parts.append(f'<td style="{cell_style}">')
        html_parts.append(f'<a href="{url}" style="{style}">{escape(label)}</a>')
        html_parts.append("</td>")

    html_parts.append("</tr>")
    html_parts.append("</table>")
    html_parts.append("</td></tr>")
    html_parts.append("</table>")

    note = "These links work until the session starts."
    text_parts.append(f"\n{note}")
    html_parts.append('<p style="margin:0 0 16px 0;font-size:14px;color:#6b625a;">' + note + "</p>")

    return "\n".join(text_parts), "\n".join(html_parts)


def _ttl_until_session_start(session) -> timedelta:
    """Calculate TTL until session starts."""
    now = timezone.now()
    if session.starts_at <= now:
        # Session already started, minimum TTL
        return timedelta(minutes=1)
    return session.starts_at - now

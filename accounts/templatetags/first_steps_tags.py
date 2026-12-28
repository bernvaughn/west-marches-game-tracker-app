from django import template

from accounts.first_steps import all_done, step_rows
from core.request_memo import memo

register = template.Library()


@register.inclusion_tag("accounts/_first_steps.html", takes_context=True)
def first_steps_card(context, place="below"):
    """Show the First steps card to a club admin who has not hidden it.

    The card sits at the "top" of the club home while a step is open, and
    "below" the session desk once all steps are done.
    """
    request = context.get("request")
    membership = getattr(request, "membership", None)
    if membership is None or not membership.is_club_admin or membership.first_steps_dismissed_at:
        return {"show": False}

    def compute():
        rows = step_rows(request.club)
        return rows, all_done(rows)

    rows, done = memo(("first_steps_card", request.club.pk, membership.pk), compute)
    if (place == "top") == done:
        return {"show": False}
    return {
        "show": True,
        "rows": rows,
        "all_done": done,
        "done_count": sum(1 for r in rows if r["done"]),
        "club": request.club,
        "next": request.get_full_path(),
        "csrf_token": context.get("csrf_token"),
    }

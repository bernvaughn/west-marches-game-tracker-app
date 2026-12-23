from django import template

from accounts.first_steps import all_done, step_rows

register = template.Library()


@register.inclusion_tag("accounts/_first_steps.html", takes_context=True)
def first_steps_card(context):
    """Show the First steps card to a club admin who has not hidden it."""
    request = context.get("request")
    membership = getattr(request, "membership", None)
    if membership is None or not membership.is_club_admin or membership.first_steps_dismissed_at:
        return {"show": False}
    rows = step_rows(request.club)
    if all_done(rows):
        return {"show": False}
    return {
        "show": True,
        "rows": rows,
        "done_count": sum(1 for r in rows if r["done"]),
        "club": request.club,
        "next": request.get_full_path(),
        "csrf_token": context.get("csrf_token"),
    }

"""The story so far: every session recap on one page, oldest first."""

from django.core.paginator import Paginator
from django.shortcuts import render
from django.views.decorators.http import require_safe

from accounts.permissions import club_member_required

from .. import story

PAGE_SIZE = 20


@require_safe
@club_member_required
def story_page(request, club_slug):
    club = request.club
    paginator = Paginator(story.story_sessions(club), PAGE_SIZE)
    page = paginator.get_page(request.GET.get("page"))
    sessions = list(page.object_list)
    recaps = story.recap_entries(sessions)
    rows = []
    for session in sessions:
        day = story.session_day(club, session)
        rows.append(
            {
                "kind": "session",
                "date": day,
                "session": session,
                "recaps": recaps.get(session.pk, []),
            }
        )
    last_day = rows[-1]["date"] if rows else None
    after = None
    if page.number > 1:
        previous = paginator.page(page.number - 1).object_list
        after = story.session_day(club, previous[len(previous) - 1])
    until = None if page.number == paginator.num_pages else last_day
    if not rows and paginator.num_pages <= 1:
        after = until = None
    events = story.events_between(club, after, until)
    # On the same day the session comes first.
    items = sorted(rows + events, key=lambda row: (row["date"], row["kind"] != "session"))
    return render(
        request,
        "play_sessions/story.html",
        {
            "club": club,
            "items": items,
            "page_obj": page,
            "page_range": paginator.get_elided_page_range(page.number),
            "show_latest": paginator.num_pages > 1 and page.number < paginator.num_pages,
            "last_page": paginator.num_pages,
        },
    )

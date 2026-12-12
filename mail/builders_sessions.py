local_end = to_club_local(club, session.ends_at) if session.ends_at else None

    time_str = local_start.strftime("%l:%M %p").strip()
    if local_end:
        time_str = f"{time_str} - {local_end.strftime('%l:%M %p').strip()}"
    date_str = local_start.strftime("%A, %B %d, %Y")

    detail_rows = [
        {"label": "Date", "value": f"{date_str} at {time_str}"},
        {"label": "Location", "value": session.location or "Not specified"},
    ]

    context["detail_rows"] = detail_rows
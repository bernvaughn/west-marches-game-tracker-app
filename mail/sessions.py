"""Helpers for the sessions of a person."""

from django.contrib.sessions.models import Session


def end_all_sessions(user):
    """Delete all Session rows for the given user."""
    user_id_str = str(user.pk)
    sessions_to_delete = []
    for session in Session.objects.all():
        try:
            decoded = session.get_decoded()
            if decoded.get("_auth_user_id") == user_id_str:
                sessions_to_delete.append(session.session_key)
        except Exception:
            continue
    if sessions_to_delete:
        Session.objects.filter(session_key__in=sessions_to_delete).delete()

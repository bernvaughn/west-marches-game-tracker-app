from django.db import migrations
from django.db.models import Exists, OuterRef, Subquery


def _default_table(SessionTable):
    return Subquery(
        SessionTable.objects.filter(session=OuterRef("session"), is_default=True).values("pk")[:1]
    )


def forward(apps, schema_editor):
    PlaySession = apps.get_model("play_sessions", "PlaySession")
    SessionTable = apps.get_model("play_sessions", "SessionTable")
    SessionAttendance = apps.get_model("play_sessions", "SessionAttendance")
    SessionWrapup = apps.get_model("play_sessions", "SessionWrapup")

    missing = PlaySession.objects.exclude(
        pk__in=SessionTable.objects.filter(is_default=True).values("session_id")
    )
    batch = []
    for pk, recap in missing.values_list("pk", "recap").iterator():
        batch.append(SessionTable(session_id=pk, is_default=True, recap=recap))
        if len(batch) >= 500:
            SessionTable.objects.bulk_create(batch)
            batch = []
    if batch:
        SessionTable.objects.bulk_create(batch)

    default = _default_table(SessionTable)
    SessionAttendance.objects.filter(played=True, table__isnull=True).update(table=default)
    SessionWrapup.objects.filter(table__isnull=True, undone_at__isnull=False).update(table=default)
    # An active wrap-up stays untabled when its default table already has one.
    # The unique constraint forbids a second; the D1 helpers count it anyway.
    already = SessionWrapup.objects.filter(
        table__is_default=True, table__session=OuterRef("session"), undone_at__isnull=True
    )
    SessionWrapup.objects.filter(table__isnull=True, undone_at__isnull=True).exclude(
        Exists(already)
    ).update(table=default)

    # Never overwrite a recap that someone already wrote on the table.
    blank = SessionTable.objects.filter(is_default=True, recap="")
    blank.update(
        recap=Subquery(PlaySession.objects.filter(pk=OuterRef("session_id")).values("recap")[:1])
    )


def backward(apps, schema_editor):
    SessionTable = apps.get_model("play_sessions", "SessionTable")
    SessionAttendance = apps.get_model("play_sessions", "SessionAttendance")
    SessionWrapup = apps.get_model("play_sessions", "SessionWrapup")

    SessionAttendance.objects.filter(table__is_default=True).update(table=None)
    SessionWrapup.objects.filter(table__is_default=True).update(table=None)
    # Keep a default table that holds a TableUpdate: deleting it would cascade
    # and delete the proposal. A table with a GM is not one this step made.
    SessionTable.objects.filter(
        is_default=True, gm__isnull=True, updates__isnull=True, seats__isnull=True,
        wrapups__isnull=True,
    ).delete()


class Migration(migrations.Migration):
    dependencies = [("play_sessions", "0015_session_tables")]

    operations = [migrations.RunPython(forward, backward)]

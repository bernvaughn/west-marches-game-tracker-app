"""Play tracker URLs. A view answers 404 until the slice that owns it lands."""

from django.urls import path

from . import (
    views_copy,
    views_list,
    views_notes,
    views_rest,
    views_start,
    views_table_sheet,
    views_table_sheets,
    views_track,
)

app_name = "play_tracker"

urlpatterns = [
    path("characters/<int:pk>/table-sheet/", views_table_sheet.table_sheet, name="table_sheet"),
    path("table-sheets/", views_table_sheets.table_sheets, name="table_sheets"),
    path("table-sheets/print/", views_table_sheets.table_sheets_print, name="table_sheets_print"),
    path("characters/<int:pk>/start/", views_start.start, name="start"),
    path("characters/<int:pk>/copies/", views_list.copies, name="list"),
    path("copies/<int:copy_pk>/", views_copy.play_copy, name="play_copy"),
    path("copies/<int:copy_pk>/act/", views_track.act, name="act"),
    path("copies/<int:copy_pk>/undo/", views_track.undo, name="undo"),
    path("copies/<int:copy_pk>/rest/", views_rest.rest, name="rest"),
    path("copies/<int:copy_pk>/notes/", views_notes.notes, name="notes"),
    path("copies/<int:copy_pk>/rename/", views_list.rename, name="rename"),
    path("copies/<int:copy_pk>/delete/", views_list.delete, name="delete"),
]

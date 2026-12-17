from django.urls import path

from .views import (
    archive_screen,
    character_adjust,
    character_archive,
    character_classes,
    character_consume,
    character_death,
    character_favorite,
    character_junk,
    character_notes,
    character_open,
    character_print,
    character_shop,
    character_slips,
    character_starting_items,
    character_starting_reveal,
    character_xp,
    characters,
    fallen,
    selection,
    stats,
)

app_name = "characters"
urlpatterns = [
    path("", characters.IndexView.as_view(), name="index"),
    path("mine/", characters.MineView.as_view(), name="mine"),
    path("archived/", archive_screen.archived, name="archived"),
    path("fallen/", fallen.fallen, name="fallen"),
    path("directory/", characters.DirectoryView.as_view(), name="directory"),
    path("new/", characters.CreateView.as_view(), name="create"),
    path("select/", selection.select, name="select"),
    path("slips/", character_slips.slips, name="slips"),
    path("slips/print/", character_slips.slips_print, name="slips_print"),
    path("<int:pk>/", characters.DetailView.as_view(), name="detail"),
    path("<int:pk>/edit/", characters.EditView.as_view(), name="edit"),
    path("<int:pk>/classes/", character_classes.classes, name="classes"),
    path("<int:pk>/handover/", characters.HandoverView.as_view(), name="handover"),
    path("<int:pk>/adjust/", character_adjust.adjust, name="adjust"),
    path("<int:pk>/consume/", character_adjust.consume, name="consume"),
    path("<int:pk>/print/", character_print.print_items, name="print_items"),
    path("<int:pk>/items/<int:item_pk>/print/", character_print.print_item, name="print_item"),
    path("<int:pk>/shop/", character_shop.shop_toggle, name="shop_toggle"),
    path(
        "<int:pk>/items/<int:item_pk>/consume/",
        character_consume.player_consume,
        name="player_consume",
    ),
    path("<int:pk>/items/<int:item_pk>/junk/", character_junk.junk, name="junk"),
    path("<int:pk>/items/<int:item_pk>/note/", character_notes.note, name="note"),
    path(
        "<int:pk>/items/<int:item_pk>/favorite/",
        character_favorite.favorite,
        name="favorite",
    ),
    path(
        "<int:pk>/items/<int:item_pk>/open/",
        character_open.open_container_view,
        name="open_container",
    ),
    path(
        "<int:pk>/print-session-pack/",
        character_print.print_session_pack,
        name="print_session_pack",
    ),
    path(
        "<int:pk>/starting-equipment/reveal/",
        character_starting_reveal.character_starting_reveal,
        name="starting_reveal",
    ),
    # Starting items mark done / undo
    path(
        "<int:pk>/starting-items/mark-done/",
        character_starting_items.starting_items_mark_done,
        name="starting_items_mark_done",
    ),
    path(
        "<int:pk>/starting-items/undo/",
        character_starting_items.starting_items_undo,
        name="starting_items_undo",
    ),
    path("<int:pk>/preview/", selection.character_preview, name="preview"),
    path("bulk-award/", character_adjust.bulk_award, name="bulk_award"),
    path(
        "bulk-award/loot/<int:item_pk>/", character_adjust.bulk_award_loot, name="bulk_award_loot"
    ),
    # Death and archive (C1 stubs)
    path("<int:pk>/death/", character_death.death, name="death"),
    path("<int:pk>/death/undo/", character_death.death_undo, name="death_undo"),
    path("stats/", stats.stats, name="stats"),
    path("<int:pk>/archive/", character_archive.archive, name="archive"),
    path("<int:pk>/unarchive/", character_archive.unarchive, name="unarchive"),
    path("<int:pk>/xp/", character_xp.add_xp, name="xp_add"),
    path("<int:pk>/level-up/", character_xp.level_up, name="level_up"),
]

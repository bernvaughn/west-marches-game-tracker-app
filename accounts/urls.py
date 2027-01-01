from django.urls import path
from django.views.generic import RedirectView

from .views import (
    cleared_points,
    club_archive,
    club_export,
    club_settings,
    club_transfer,
    core,
    dashboard,
    dashboard_consumables,
    dashboard_downtime,
    dashboard_quests,
    dashboard_quick_actions,
    hints,
    home_notices,
    inbox,
    invites_manage,
    leave,
    passwords,
    people,
    people_archive,
    pins,
    plan_use,
    review_inbox,
    search,
    starter_review,
)

app_name = "accounts"
urlpatterns = [
    path("", people.member_list, name="index"),
    path("people/leave/", leave.leave_club, name="leave_club"),
    path("dashboard/", dashboard.player_dashboard, name="player_dashboard"),
    path(
        "dashboard/partial/quick_action_sell_junk/",
        dashboard_quick_actions.quick_action_sell_junk,
        name="quick_action_sell_junk",
    ),
    path(
        "dashboard/partial/quick_action_buy_potions/",
        dashboard_quick_actions.quick_action_buy_potions,
        name="quick_action_buy_potions",
    ),
    path(
        "dashboard/partial/downtime_spend/<int:action_pk>/",
        dashboard_downtime.DowntimeSpendView.as_view(),
        name="dashboard_downtime_spend",
    ),
    path(
        "dashboard/partial/<str:provider_key>/",
        dashboard.dashboard_partial,
        name="dashboard_partial",
    ),
    path(
        "dashboard/partial/quest_turnin/<int:quest_pk>/",
        dashboard_quests.DashboardQuestTurninView.as_view(),
        name="dashboard_quest_turnin",
    ),
    path(
        "characters/<int:pk>/preview/",
        dashboard.character_preview,
        name="character_preview",
    ),
    path(
        "characters/<int:pk>/print-session-pack-modal/",
        dashboard.print_session_pack_modal,
        name="print_session_pack_modal",
    ),
    path(
        "dashboard/partial/consumable_consume/<int:item_pk>/",
        dashboard_consumables.ConsumableConsumeView.as_view(),
        name="consumable_consume_partial",
    ),
    path("invited/", people.whitelist, name="whitelist"),
    path(
        "invited/<slug:kind>/<int:pk>/resend/",
        invites_manage.invite_resend,
        name="invite_resend",
    ),
    path(
        "invited/<slug:kind>/<int:pk>/remove/",
        invites_manage.invite_remove,
        name="invite_remove",
    ),
    path(
        "whitelist/",
        RedirectView.as_view(pattern_name="accounts:whitelist", permanent=True, query_string=True),
        name="whitelist_old",
    ),
    path(
        "members/<int:membership_id>/reset-password/",
        passwords.reset_password,
        name="reset_password",
    ),
    path(
        "people/<int:pk>/roles/",
        people.member_roles,
        name="member_roles",
    ),
    path("people/<int:pk>/deactivate/", people.member_deactivate, name="member_deactivate"),
    path(
        "people/<int:pk>/archive-characters/",
        people_archive.member_archive_characters,
        name="member_archive_characters",
    ),
    path("people/<int:pk>/reactivate/", people.member_reactivate, name="member_reactivate"),
    path("messages/new/", inbox.message_new, name="message_new"),
    path("messages/stock/new/", inbox.stock_request_new, name="stock_request_new"),
    path("messages/", inbox.message_inbox, name="message_inbox"),
    path("messages/<int:pk>/status/", inbox.message_status, name="message_status"),
    path("messages/bulk-status/", inbox.message_bulk_status, name="message_bulk_status"),
    path(
        "messages/<int:pk>/status/<slug:status>/confirm/",
        inbox.message_status_confirm,
        name="message_status_confirm",
    ),
    path(
        "messages/<int:pk>/give/coins/",
        inbox.message_give,
        {"kind": "coins"},
        name="message_give_coins",
    ),
    path(
        "messages/<int:pk>/give/items/",
        inbox.message_give,
        {"kind": "items"},
        name="message_give_items",
    ),
    path(
        "messages/<int:pk>/give/map/",
        inbox.message_give,
        {"kind": "map"},
        name="message_give_map",
    ),
    path(
        "messages/<int:pk>/",
        inbox.message_detail,
        name="message_detail",
    ),
    path("settings/", club_settings.club_settings, name="club_settings"),
    path("settings/plan/", plan_use.plan_use, name="club_plan_use"),
    path(
        "settings/cleared-points/",
        cleared_points.cleared_points,
        name="club_cleared_points",
    ),
    path("starter/", starter_review.review, name="starter_review"),
    path("starter/keep-all/", starter_review.keep_all, name="starter_keep_all"),
    path("starter/<str:kind>/<int:pk>/keep/", starter_review.keep, name="starter_keep"),
    path("starter/<str:kind>/<int:pk>/delete/", starter_review.delete, name="starter_delete"),
    path("settings/transfer/", club_transfer.club_transfer, name="club_transfer"),
    path(
        "settings/transfer/<int:pk>/cancel/",
        club_transfer.transfer_cancel,
        name="club_transfer_cancel",
    ),
    path("settings/export/", club_export.club_export, name="club_export"),
    path(
        "settings/export/<int:pk>/download/",
        club_export.club_export_download,
        name="club_export_download",
    ),
    path("archive/", club_archive.club_archive, name="club_archive"),
    path("archive/restore/", club_archive.club_restore, name="club_restore"),
    path("donate/", core.donate, name="donate"),
    # Review inbox (I0)
    path("review/", review_inbox.review_inbox, name="review_inbox"),
    path(
        "review/preview/<str:source>/<str:item_key>/",
        review_inbox.review_inbox_preview,
        name="review_inbox_preview",
    ),
    path("review/decide/", review_inbox.review_inbox_decide, name="review_inbox_decide"),
    # GM home pins (U572)
    path("home/pins/pin/", pins.pin, name="home_pin"),
    path("home/pins/unpin/", pins.unpin, name="home_unpin"),
    path("home/pins/move/", pins.move, name="home_pin_move"),
    path("hints/dismiss/", hints.dismiss, name="dismiss_hint"),
    path("home/dismiss/<slug:notice>/", home_notices.dismiss, name="dismiss_home_notice"),
]

# Ctrl+K search (U570): club-scoped JSON results for characters, items, shops, quests and people.
urlpatterns += [
    path("search/", search.search, name="search"),
]

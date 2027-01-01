from django.apps import AppConfig


def is_admin(r):
    return bool(r.user.is_superuser or (r.membership and r.membership.is_club_admin))


def is_gm(r):
    return bool(r.user.is_superuser or (r.membership and r.membership.is_game_master))


def is_gm_or_admin(r):
    return bool(
        r.user.is_superuser
        or (r.membership and (r.membership.is_game_master or r.membership.is_club_admin))
    )


def is_member(r):
    return r.membership is not None


def is_member_or_site_admin(r):
    return is_member(r) or r.user.is_superuser


def not_admin(r):
    return not is_admin(r)


def not_gm_or_admin(r):
    return not is_gm_or_admin(r)


def has_donate_url(r):
    from .context_processors import valid_donate_url

    return bool(valid_donate_url())


class AccountsConfig(AppConfig):
    name = "accounts"

    def ready(self):
        from django.core.signals import got_request_exception

        from wishlist.providers import WishlistDashboardProvider

        from . import approvals, navigation, review_inbox
        from .approval_providers import left_characters, open_messages, waiting_join_requests
        from .dashboard_providers import (
            ConsumablesDashboardProvider,
            HeaderDashboardProvider,
            MapDashboardProvider,
            MessagesDashboardProvider,
            MyMessagesDashboardProvider,
            NoticesDashboardProvider,
            PlayerShopDashboardProvider,
            SessionDayDashboardProvider,
            register_provider,
        )
        from .dashboard_ready import ReadyDashboardProvider
        from .dashboard_since import SinceDashboardProvider
        from .error_reports import file_error_report
        from .inbox_source import SOURCE as message_inbox_source
        from .ratelimit import clear_login_failures
        from .signals import password_set

        got_request_exception.connect(file_error_report, dispatch_uid="accounts.error_reports")
        password_set.connect(clear_login_failures, dispatch_uid="accounts.clear_login_failures")
        approvals.register(open_messages)
        approvals.register(left_characters)
        approvals.register(waiting_join_requests)
        review_inbox.register(message_inbox_source)
        reg = navigation.register
        reg(
            "home",
            "Dashboard",
            "accounts:player_dashboard",
            is_member_or_site_admin,
            5,
            icon="speedometer2",
            shortcut_order=0,
            shortcut_label="Dashboard",
            also_current=("club_home",),
        )
        reg("club", "People", "accounts:index", None, 10, icon="people")
        reg(
            "club",
            "Message the admins",
            "accounts:message_new",
            is_member,
            20,
            icon="chat-left-text",
        )
        reg(
            "items",
            "Request stock",
            "accounts:stock_request_new",
            is_member,
            30,
            icon="box-arrow-up",
        )
        reg(
            "club",
            "Invites",
            "accounts:whitelist",
            is_admin,
            30,
            icon="person-check",
            also_current=("invites:links", "invites:requests"),
        )
        reg("club", "Inbox", "accounts:message_inbox", is_admin, 40, icon="inbox")
        reg("club", "Review inbox", "accounts:review_inbox", is_gm_or_admin, 35, icon="inboxes")
        reg("club", "Club settings", "accounts:club_settings", is_admin, 50, icon="gear")

        # Account links (visible to all authenticated users, not club-specific)
        reg(
            "account",
            "Your clubs",
            "your_clubs",
            lambda r: True,
            10,
            icon="houses",
            club_required=False,
        )
        reg(
            "account",
            "Change password",
            "password_change",
            lambda r: True,
            20,
            icon="key",
            club_required=False,
        )
        reg("account", "Donate", "donate", has_donate_url, 30, icon="heart", club_required=False)

        # Register built-in dashboard providers
        register_provider(HeaderDashboardProvider())
        register_provider(ReadyDashboardProvider())
        register_provider(NoticesDashboardProvider())
        register_provider(SinceDashboardProvider())
        register_provider(MapDashboardProvider())
        register_provider(SessionDayDashboardProvider())
        register_provider(MessagesDashboardProvider())
        register_provider(MyMessagesDashboardProvider())
        register_provider(PlayerShopDashboardProvider())
        register_provider(ConsumablesDashboardProvider())
        register_provider(WishlistDashboardProvider())

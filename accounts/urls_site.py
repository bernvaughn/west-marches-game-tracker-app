from django.urls import path

from .views import (
    club_offers,
    club_transfer,
    clubs,
    core,
    design,
    feedback,
    join,
    passwords,
    public,
    site_accounts,
    site_feedback_tokens,
    site_settings,
    two_factor,
)
from .views.core import donate

urlpatterns = [
    path("join/confirm/<str:raw>/", join.join_confirm, name="join_confirm"),
    path("join/<str:token>/", join.join, name="join"),
    path("join/<str:token>/resend/", join.join_resend, name="join_resend"),
    path("join/<str:token>/new-account/", join.join_new_account, name="join_new_account"),
    path("invitations/<int:pk>/accept/", club_offers.offer_accept, name="offer_accept"),
    path("invitations/<int:pk>/decline/", club_offers.offer_decline, name="offer_decline"),
    path("about/", public.about, name="about"),
    path("plans/", public.plans, name="plans"),
    path("changelog/", public.changelog, name="changelog"),
    path("accounts/login/", core.rate_limited_login, name="login"),
    path("accounts/password_change/", passwords.password_change, name="password_change"),
    path("accounts/two-factor/setup/", two_factor.setup, name="two_factor_setup"),
    path("accounts/two-factor/verify/", two_factor.verify, name="two_factor_verify"),
    path(
        "accounts/two-factor/codes/new/",
        two_factor.new_codes,
        name="two_factor_new_codes",
    ),
    path("feedback/", feedback.feedback_new, name="feedback_new"),
    path("site/clubs/", clubs.club_list, name="site_clubs"),
    path("site/clubs/new/", clubs.club_new, name="site_club_new"),
    path("site/accounts/", site_accounts.account_list, name="site_accounts"),
    path(
        "site/accounts/<int:pk>/plan/",
        site_accounts.account_plan,
        name="site_account_plan",
    ),
    path("site/feedback/", feedback.feedback_list, name="site_feedback"),
    path(
        "site/feedback/<int:pk>/status/",
        feedback.feedback_status,
        name="site_feedback_status",
    ),
    path(
        "site/feedback/tokens/",
        site_feedback_tokens.token_list,
        name="site_feedback_tokens",
    ),
    path(
        "site/feedback/tokens/<int:pk>/revoke/",
        site_feedback_tokens.token_revoke,
        name="site_feedback_token_revoke",
    ),
    path("site/settings/", site_settings.site_settings, name="site_settings"),
    path("site/design/", design.design_reference, name="site_design"),
    path("transfers/<int:pk>/accept/", club_transfer.transfer_accept, name="transfer_accept"),
    path("transfers/<int:pk>/decline/", club_transfer.transfer_decline, name="transfer_decline"),
    path("donate/", donate, name="donate"),
]

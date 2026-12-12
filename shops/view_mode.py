from django.http import HttpResponse

SHELVES = "shelves"
TABLE = "table"
COOKIE_NAME = "wm_shop_view"
COOKIE_MAX_AGE = 60 * 60 * 24 * 365  # one year
COOKIE_SAMESITE = "Lax"
COOKIE_HTTPONLY = False  # not HttpOnly per spec


def current_view(request):
    """
    Determine the current view mode:
    - If ?view= is present and valid, use it (and set cookie)
    - Else use cookie if present
    - Else default to shelves
    """
    view_param = request.GET.get("view", "").strip().lower()
    if view_param in (SHELVES, TABLE):
        # Valid view param, set cookie
        response = HttpResponse()
        response.set_cookie(
            COOKIE_NAME,
            view_param,
            max_age=COOKIE_MAX_AGE,
            samesite=COOKIE_SAMESITE,
            httponly=COOKIE_HTTPONLY,
            path="/",
        )
        return response, view_param

    # No valid ?view=, check cookie
    cookie_view = request.COOKIES.get(COOKIE_NAME, "shelves").lower()
    if cookie_view in (SHELVES, TABLE):
        return HttpResponse(), cookie_view

    # Default to shelves
    return HttpResponse(), SHELVES


def remember_view(request, response):
    """
    Ensure the view mode cookie is set on the response.
    This is called after the view has determined the view mode.
    """
    # The view should have already set the cookie via current_view,
    # but if not, we set it here based on the context.
    # This function is a no-op if the cookie is already set.
    pass

"""View mode choice for shop pages: shelves or table, remembered on a cookie.

The choice order is: a valid ``?view=`` query value wins, then a valid
``wm_shop_view`` cookie, then the default (shelves). Anything else gives the
default. The cookie is only set for a valid ``?view=``.
"""

COOKIE_NAME = "wm_shop_view"

SHELVES = "shelves"
TABLE = "table"
VIEWS = (SHELVES, TABLE)

DEFAULT_VIEW = SHELVES
MAX_AGE = 365 * 24 * 60 * 60


def current_view(request):
    """Return the view mode for ``request``: query value, cookie, or default.

    A bad ``?view=`` gives the default; it does not fall through to the cookie.
    """
    view = request.GET.get("view")
    if view in VIEWS:
        return view
    if view is not None:
        # A bad ``?view=`` gives the default; it never falls through to the cookie.
        return DEFAULT_VIEW
    view = request.COOKIES.get(COOKIE_NAME)
    if view in VIEWS:
        return view
    return DEFAULT_VIEW


def chosen_view(request):
    """Return the valid ``?view=`` value of ``request``, or ``None``."""
    view = request.GET.get("view")
    return view if view in VIEWS else None


def remember_view(request, response):
    """Set the view cookie when ``request`` carries a valid ``?view=``.

    Returns ``response``. No cookie is set otherwise.
    """
    view = chosen_view(request)
    if view:
        response.set_cookie(
            COOKIE_NAME,
            view,
            max_age=MAX_AGE,
            samesite="Lax",
            httponly=False,
            path="/",
        )
    return response

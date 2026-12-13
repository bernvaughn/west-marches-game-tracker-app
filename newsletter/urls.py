"""Newsletter URL configuration.

Collects urlpatterns from every urls_<feature> module. The namespace comes
from app_name, so reversing uses newsletter:<name>.
"""

from . import core

app_name = "newsletter"

urlpatterns = core.collect_urlpatterns("urlpatterns")

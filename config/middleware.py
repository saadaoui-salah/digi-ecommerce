"""Keep the Django admin behind the reverse proxy.

nginx is the only server that serves the admin's static files (see
nginx.conf), so opening the admin on the raw backend port shows an unstyled
page with broken icons. It still accepts logins there, which makes the
mistake easy to keep making. This middleware answers 404 for /admin/ unless
nginx marked the request, so the backend port stays API-only.

The check is a marker, not a security boundary: it stops people from
accidentally using the wrong port, and the admin is still protected by its
own login.
"""

import sys

from django.http import Http404

#: Header nginx adds to every request it proxies (see nginx.conf).
PROXY_HEADER = "HTTP_X_ADMIN_ORIGIN"
PROXY_VALUE = "nginx"

ADMIN_ROOT = "/admin/"


def _is_admin_path(path):
    return path == ADMIN_ROOT.rstrip("/") or path.startswith(ADMIN_ROOT)


def _direct_access_allowed():
    """True when this process serves the admin itself, without nginx."""
    # Local development: runserver serves the static files too.
    if any(arg.startswith("runserver") for arg in sys.argv):
        return True
    # The test client never goes through nginx, and the admin tests hit it
    # directly. Tests that want the guard patch DIRECT_ACCESS_ALLOWED.
    return "test" in sys.argv or "pytest" in sys.modules


DIRECT_ACCESS_ALLOWED = _direct_access_allowed()


class AdminProxyMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if (
            _is_admin_path(request.path)
            and not DIRECT_ACCESS_ALLOWED
            and request.META.get(PROXY_HEADER) != PROXY_VALUE
        ):
            raise Http404("The admin is only served through nginx.")
        return self.get_response(request)

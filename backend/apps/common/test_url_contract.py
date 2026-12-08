"""Guards that URL capture names match the view methods that receive them.

Django passes every named capture to a view as a keyword argument, so a route
written as ``<int:pk>`` cannot serve a method declared
``def post(self, request, promotion_pk)``. The resulting ``TypeError`` escapes
DRF's exception handling, so the caller only ever sees the generic
"request could not be completed" 500 -- which is how the promotion-code endpoint
shipped. Walking the real urlconf here turns that mistake into a named failure
instead of an unserviceable error page.
"""

import inspect

from django.test import SimpleTestCase
from django.urls import get_resolver
from django.urls.resolvers import URLPattern, URLResolver

HANDLER_NAMES = ("get", "post", "put", "patch", "delete", "head", "options", "trace")


def iter_url_patterns(resolver=None, prefix=""):
    """Yield ``(full_path, pattern)`` for every leaf route in the urlconf."""
    resolver = resolver or get_resolver()
    for entry in resolver.url_patterns:
        if isinstance(entry, URLResolver):
            yield from iter_url_patterns(entry, prefix + str(entry.pattern))
        elif isinstance(entry, URLPattern):
            yield prefix + str(entry.pattern), entry


class UrlKwargContractTests(SimpleTestCase):
    def test_every_capture_name_is_accepted_by_the_view(self):
        problems = []
        for path, pattern in iter_url_patterns():
            captures = sorted(pattern.pattern.regex.groupindex)
            callback = pattern.callback
            view_class = getattr(callback, "cls", None) or getattr(callback, "view_class", None)
            # Function-based views (static file serving, Django admin, the
            # i18n catalogue) take their captures as **kwargs by construction.
            if not captures or view_class is None:
                continue
            for handler_name in HANDLER_NAMES:
                handler = getattr(view_class, handler_name, None)
                if handler is None or not callable(handler):
                    continue
                parameters = inspect.signature(handler).parameters
                if any(p.kind is inspect.Parameter.VAR_KEYWORD for p in parameters.values()):
                    continue  # the handler forwards whatever it is handed
                unexpected = [name for name in captures if name not in parameters]
                if unexpected:
                    problems.append(
                        f"/{path} -> {view_class.__name__}.{handler_name}() cannot accept "
                        f"{', '.join(unexpected)}; rename the capture or the argument"
                    )
        self.assertEqual(problems, [], "\n".join(problems))

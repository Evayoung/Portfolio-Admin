"""Request-scoped security context shared by middleware and page rendering."""

from contextvars import ContextVar

csrf_token_context: ContextVar[str] = ContextVar("neo_admin_csrf_token", default="")

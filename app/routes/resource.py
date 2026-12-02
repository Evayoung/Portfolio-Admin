"""Dynamic CRUD routes for schema-driven resources.

Provides list/create/edit/save/delete endpoints driven by TableConfig.
HTMX-powered pagination and live search.
"""
from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import quote

from fasthtml.common import Div, P, Span 
from faststrap import Icon
from starlette.requests import Request
from starlette.responses import RedirectResponse

from app.presentation.crud_helpers import (
    delete_confirm_modal,
    resource_form,
    resource_table,
) 
from app.presentation.shell import page_frame
from app.schema import TABLES, TableConfig
from app.infrastructure.supabase_client import service_role_is_configured


# ── Supabase REST helpers (local to this module) ──────────────────────────

def _rest_request(method: str, path: str, *, payload=None, prefer=None, query="", use_service_role=False, with_count=False):
    """Generic Supabase REST request."""
    import json
    import ssl
    from urllib.request import Request as UrllibRequest, urlopen
    from app.config import settings
    from app.infrastructure.supabase_client import service_role_is_configured

    if not settings.supabase_url:
        raise RuntimeError("Supabase is not configured for resource data access.")

    headers = {
        "Content-Type": "application/json",
    }
    if method != "GET":
        if not service_role_is_configured():
            raise RuntimeError("Supabase service-role access is required for resource writes.")
        use_service_role = True
    if use_service_role and service_role_is_configured():
        headers["apikey"] = settings.supabase_service_role_key
        headers["Authorization"] = f"Bearer {settings.supabase_service_role_key}"
    else:
        headers["apikey"] = settings.supabase_anon_key
        headers["Authorization"] = f"Bearer {settings.supabase_anon_key}"

    if prefer:
        headers["Prefer"] = prefer

    url = f"{settings.supabase_url.rstrip('/')}/rest/v1/{path}{query}"
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    req = UrllibRequest(url, data=body, method=method, headers=headers)
    # Create a fresh SSL context to avoid stale session issues
    ctx = ssl.create_default_context()
    with urlopen(req, timeout=20, context=ctx) as resp:
        raw = resp.read()
        count = None
        if resp.headers.get("Content-Range"):
            try:
                count = int(resp.headers["Content-Range"].rsplit("/", 1)[1])
            except (ValueError, IndexError):
                count = None
        if not raw:
            data = None
        else:
            data = json.loads(raw.decode())
        return (data, count) if with_count else data


@dataclass(frozen=True)
class ResourceListResult:
    rows: list[dict]
    total: int
    error: str = ""


@dataclass(frozen=True)
class ResourceLookupResult:
    row: dict | None = None
    error: str = ""


def _list_rows(table: str, *, page: int = 1, per_page: int = 25, order: str = "created_at.desc",
               search_col: str = "", search_q: str = "") -> ResourceListResult:
    """Fetch a page and exact count; failures remain distinguishable from empty data."""
    # Fetch page
    offset = (page - 1) * per_page
    query = f"?select=*&order={quote(order, safe='.,')}&limit={per_page}&offset={offset}"
    if search_col and search_q:
        query += f"&{quote(search_col, safe='_')}=ilike.{quote('*' + search_q + '*', safe='*')}"
    try:
        rows, total = _rest_request("GET", table, query=query, prefer="count=exact", with_count=True)
        if not isinstance(rows, list):
            rows = []
        return ResourceListResult(rows, total if total is not None else len(rows))
    except Exception as exc:
        return ResourceListResult([], 0, str(exc))




def _get_row(table: str, pk: str, pk_value: str) -> ResourceLookupResult:
    """Fetch a single row by primary key."""
    query = f"?select=*&{quote(pk, safe='_')}=eq.{quote(pk_value, safe='')}&limit=1"
    try:
        rows = _rest_request("GET", table, query=query)
        if isinstance(rows, list) and rows:
            return ResourceLookupResult(row=rows[0])
        return ResourceLookupResult()
    except Exception as exc:
        return ResourceLookupResult(error=str(exc))


def _upsert_row(table: str, payload: dict) -> None:
    """Insert or update a row."""
    _rest_request("POST", table, payload=payload, prefer="resolution=merge-duplicates")


def _delete_row(table: str, pk: str, pk_value: str) -> None:
    """Delete a row by primary key."""
    _rest_request("DELETE", table, query=f"?{quote(pk, safe='_')}=eq.{quote(pk_value, safe='')}")


# ── Auth check ────────────────────────────────────────────────────────────

def _require_admin(request: Request):
    """Return redirect to /login if not authenticated."""
    if not request.session.get("admin_authenticated"):
        return RedirectResponse("/login", status_code=303)
    return None


# ── Page builder ──────────────────────────────────────────────────────────

def _resource_page_content(config: TableConfig, rows: list[dict], total: int,
                           page: int = 1, status: str = "") -> list:
    """Build the page content for a resource list view."""
    status_alert = ""
    if status == "saved":
        status_alert = Div("Record saved successfully.", cls="alert alert-success")
    elif status == "deleted":
        status_alert = Div("Record deleted.", cls="alert alert-warning")
    elif status == "error":
        status_alert = Div("An error occurred. Please try again.", cls="alert alert-danger")
    elif status == "load_error":
        status_alert = Div("Could not load records. Check the Supabase connection and retry. An empty list is shown only after a successful response.", cls="alert alert-danger")

    content = [
        status_alert,
    ]

    # Summary cards
    content.append(
        Div(
            Div(
                Div(Icon(config.icon, cls="me-2"), config.label, cls="h5 fw-bold mb-1"),
                P(config.description or f"Manage {config.label.lower()} records.", cls="text-muted mb-0 small"),
                cls="col",
            ),
            Div(
                Div(total, cls="h3 fw-bold mb-0"),
                Span("Total Records", cls="text-muted small"),
                cls="text-end",
            ) if total else "",
            cls="row align-items-center mb-4",
        )
    )

    # Create form (non-readonly only)
    if not config.readonly and service_role_is_configured():
        content.append(resource_form(config))
    elif not config.readonly:
        content.append(Div("Admin write access is unavailable. Configure the Supabase service-role key to create or edit records.", cls="alert alert-warning"))

    # Data table
    content.append(resource_table(config, rows, page=page, total=total))

    return content


# ── Route handlers ────────────────────────────────────────────────────────

def register_resource_routes(app):
    """Register all dynamic CRUD routes on the FastHTML app."""

    @app.get("/resource/{key}")
    def resource_list(request: Request, key: str, status: str = "", page: int = 1):
        redirect = _require_admin(request)
        if redirect:
            return redirect

        config = TABLES.get(key)
        if not config:
            return RedirectResponse("/")

        result = _list_rows(config.table, page=page, order=config.order)
        rows, total = result.rows, result.total
        if result.error:
            status = "load_error"

        try:
            content = _resource_page_content(config, rows, total, page=page, status=status)
        except Exception as exc:
            import traceback
            traceback.print_exc()
            content = [Div(f"Error rendering page: {exc}", cls="alert alert-danger")]

        return page_frame(
            *content,
            current=f"/resource/{key}",
            title=config.label,
        )

    @app.get("/resource/{key}/table")
    def resource_table_htmx(request: Request, key: str, page: int = 1):
        """HTMX endpoint for paginated table content."""
        redirect = _require_admin(request)
        if redirect:
            return redirect

        config = TABLES.get(key)
        if not config:
            return ""

        result = _list_rows(config.table, page=page, order=config.order)
        if result.error:
            return Div(P("Could not load records. Check the Supabase connection and retry.", cls="mb-0"), cls="alert alert-danger")
        return resource_table(config, result.rows, page=page, total=result.total)

    @app.get("/resource/{key}/{pk_value:path}")
    def resource_edit(request: Request, key: str, pk_value: str):
        redirect = _require_admin(request)
        if redirect:
            return redirect

        config = TABLES.get(key)
        if not config:
            return RedirectResponse("/")

        lookup = _get_row(config.table, config.pk, pk_value)
        if lookup.error:
            return page_frame(
                Div(P("Could not load this record. Check the Supabase connection and retry.", cls="mb-0"), cls="alert alert-danger"),
                current=f"/resource/{key}", title=f"Load {config.label.rstrip('s')}",
            )
        row = lookup.row
        if row is None:
            return RedirectResponse(f"/resource/{key}?status=error")

        content = _resource_page_content(config, [], 0)
        # Replace the form with an edit form
        if not config.readonly and service_role_is_configured():
            content[1:2] = [resource_form(config, row=row)]
        elif not config.readonly:
            content[1:2] = [Div("Admin write access is unavailable. This record is shown read-only until service-role access is configured.", cls="alert alert-warning")]

        return page_frame(
            *content,
            current=f"/resource/{key}",
            title=f"Edit {config.label.rstrip('s')}",
        )

    @app.post("/resource/{key}/save")
    async def resource_save(request: Request, key: str):
        redirect = _require_admin(request)
        if redirect:
            return redirect

        config = TABLES.get(key)
        if not config or config.readonly:
            return RedirectResponse("/")

        form = await request.form()
        payload = {}
        for fld in config.fields:
            if fld.name == config.pk and config.pk_kind == "generated":
                continue  # Skip PK for auto-generated
            val = form.get(fld.name, "")
            if fld.kind == "checkbox":
                payload[fld.name] = val == "true" or val is True
            elif fld.kind == "number":
                try:
                    payload[fld.name] = int(val) if val else (fld.default or 0)
                except (ValueError, TypeError):
                    payload[fld.name] = fld.default or 0
            else:
                payload[fld.name] = str(val).strip() if val else ""

        pk_value = str(form.get(config.pk, "")).strip()

        try:
            if pk_value:
                payload[config.pk] = pk_value
            _upsert_row(config.table, payload)
        except Exception:
            return RedirectResponse(f"/resource/{key}?status=error", status_code=303)

        try:
            from app.infrastructure.audit_repository import record_audit_event
            record_audit_event(
                action="resource_updated" if pk_value else "resource_created",
                target_type=config.table,
                target_id=pk_value,
                actor_email=str(request.session.get("admin_login_email") or ""),
            )
        except Exception:
            pass

        return RedirectResponse(f"/resource/{key}?status=saved", status_code=303)

    @app.post("/resource/{key}/{pk_value:path}/delete")
    async def resource_delete(request: Request, key: str, pk_value: str):
        redirect = _require_admin(request)
        if redirect:
            return redirect

        config = TABLES.get(key)
        if not config or config.readonly:
            return RedirectResponse("/")

        try:
            _delete_row(config.table, config.pk, pk_value)
        except Exception:
            return Div(P("Delete failed. The record is still available; check the database connection and retry.", cls="mb-0"), cls="alert alert-danger")

        try:
            from app.infrastructure.audit_repository import record_audit_event
            record_audit_event(action="resource_deleted", target_type=config.table, target_id=pk_value, actor_email=str(request.session.get("admin_login_email") or ""))
        except Exception:
            pass

        # Return the updated table via HTMX
        result = _list_rows(config.table, order=config.order)
        if result.error:
            return Div(P("The record could not be deleted because the list could not be refreshed. Reload this page before retrying.", cls="mb-0"), cls="alert alert-danger")
        return resource_table(config, result.rows, total=result.total)

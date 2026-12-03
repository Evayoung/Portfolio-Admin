"""Admin-issued private project discovery links."""

from __future__ import annotations

from datetime import date, timedelta
import json
from typing import Any
from urllib.parse import quote

from fasthtml.common import Div
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, RedirectResponse, Response

from app.infrastructure.discovery_pdf import build_discovery_pdf
from app.infrastructure.discovery_repository import (
    close_discovery_link,
    create_discovery_link,
    default_discovery_questions,
    delete_discovery_link,
    get_discovery_by_token,
    get_discovery_request,
    mark_discovery_reviewed,
    public_discovery_state,
    submit_discovery_response,
    update_discovery_link,
)
from app.presentation.pages.discovery import (
    discovery_admin_page,
    discovery_detail_page,
    discovery_editor_page,
    public_discovery_page,
)


def setup_discovery_routes(app: Any) -> None:
    @app.get("/discovery")
    def discovery_admin(session, message: str = "", tone: str = "info"):
        return discovery_admin_page(message=message, tone=tone, csrf_token=session.get("_csrf_token", ""))

    @app.get("/discovery/new")
    def discovery_new(session, parent_id: str = ""):
        return discovery_editor_page(parent_id=parent_id, csrf_token=session.get("_csrf_token", ""))

    @app.post("/discovery/admin/create")
    def discovery_create(
        req: Request,
        session,
        client_name: str = "",
        client_email: str = "",
        company: str = "",
        project_title: str = "",
        track: str = "general",
        expires_on: str = "",
        purpose: str = "",
        intro_note: str = "",
        closing_note: str = "",
        parent_discovery_id: str = "",
        questions_json: str = "[]",
    ):
        try:
            questions = json.loads(questions_json)
        except (json.JSONDecodeError, TypeError):
            questions = None
        success, message, item = create_discovery_link(
            client_name=client_name,
            client_email=client_email,
            company=company,
            project_title=project_title,
            track=track,
            expires_on=expires_on,
            purpose=purpose,
            intro_note=intro_note,
            closing_note=closing_note,
            parent_discovery_id=parent_discovery_id,
            questions=questions,
            actor_email=session.get("admin_login_email", ""),
            base_url=str(req.base_url).rstrip("/") if req.url.hostname in {"localhost", "127.0.0.1", "::1"} else "",
        )
        if not success or not item:
            return Div(message, cls="alert alert-warning py-2 mb-0", role="alert")
        detail_url = f"/discovery/admin/{item['id']}"
        if req.headers.get("HX-Request", "").lower() == "true":
            return Response("", headers={"HX-Redirect": detail_url})
        return RedirectResponse(detail_url, status_code=303)

    @app.get("/discovery/admin/{record_id}")
    def discovery_admin_detail(req: Request, session, record_id: str, message: str = "", tone: str = "info"):
        local_base = str(req.base_url).rstrip("/") if req.url.hostname in {"localhost", "127.0.0.1", "::1"} else ""
        return discovery_detail_page(record_id, message=message, tone=tone, base_url=local_base, csrf_token=session.get("_csrf_token", ""))

    @app.post("/discovery/admin/{record_id}/edit")
    def discovery_edit(
        session,
        record_id: str,
        client_name: str = "",
        client_email: str = "",
        company: str = "",
        project_title: str = "",
        track: str = "general",
        expires_on: str = "",
        purpose: str = "",
        intro_note: str = "",
        closing_note: str = "",
        questions_json: str = "[]",
    ):
        try:
            questions = json.loads(questions_json)
        except (json.JSONDecodeError, TypeError):
            questions = None
        success, message = update_discovery_link(
            record_id,
            client_name=client_name,
            client_email=client_email,
            company=company,
            project_title=project_title,
            track=track,
            expires_on=expires_on,
            purpose=purpose,
            intro_note=intro_note,
            closing_note=closing_note,
            questions=questions,
            actor_email=session.get("admin_login_email", ""),
        )
        if success:
            return RedirectResponse(f"/discovery/admin/{record_id}?message={quote(message, safe='')}", status_code=303)
        return discovery_detail_page(record_id, message=message, tone="warning", csrf_token=session.get("_csrf_token", ""))

    @app.get("/discovery/admin/{record_id}/pdf")
    def discovery_admin_pdf(record_id: str):
        item = get_discovery_request(record_id)
        if not item:
            return JSONResponse({"error": "Discovery brief not found"}, status_code=404)
        pdf_path = build_discovery_pdf(item)
        raw_title = str(item.get("project_title") or "discovery-brief").strip().replace(" ", "-")
        safe_title = "".join(ch if ch.isalnum() or ch in {"-", "_"} else "-" for ch in raw_title).strip("-") or "discovery-brief"
        return FileResponse(pdf_path, filename=f"{safe_title}-discovery.pdf", media_type="application/pdf")

    @app.post("/discovery/admin/{record_id}/delete")
    def discovery_delete(session, record_id: str):
        success, message = delete_discovery_link(record_id, actor_email=session.get("admin_login_email", ""))
        if success:
            return RedirectResponse(f"/discovery?message={quote(message, safe='')}", status_code=303)
        return RedirectResponse(f"/discovery/admin/{record_id}?message={quote(message, safe='')}&tone=warning", status_code=303)

    @app.post("/discovery/admin/close")
    def discovery_close(session, record_id: str = ""):
        success, message = close_discovery_link(record_id, actor_email=session.get("admin_login_email", ""))
        if success:
            return Response("", status_code=200, headers={"HX-Redirect": f"/discovery/admin/{record_id}"})
        return Div(message, cls="alert alert-warning py-2 mb-0", role="alert")

    @app.post("/discovery/admin/review")
    def discovery_review(session, record_id: str = ""):
        success, message = mark_discovery_reviewed(record_id, actor_email=session.get("admin_login_email", ""))
        if success:
            return Response("", status_code=200, headers={"HX-Redirect": f"/discovery/admin/{record_id}"})
        return Div(message, cls="alert alert-warning py-2 mb-0", role="alert")

    # Register public token routes after static admin paths to avoid route ambiguity.
    @app.get("/discovery/{token}")
    def discovery_public(token: str):
        return public_discovery_page(token)

    @app.get("/discovery/{token}/pdf")
    def discovery_public_pdf(token: str):
        item = get_discovery_by_token(token)
        if not item or public_discovery_state(item) in {"invalid", "expired", "closed"}:
            return JSONResponse({"error": "Discovery brief not found or unavailable"}, status_code=404)
        pdf_path = build_discovery_pdf(item)
        raw_title = str(item.get("project_title") or "discovery-brief").strip().replace(" ", "-")
        safe_title = "".join(ch if ch.isalnum() or ch in {"-", "_"} else "-" for ch in raw_title).strip("-") or "discovery-brief"
        return FileResponse(pdf_path, filename=f"{safe_title}-discovery.pdf", media_type="application/pdf")

    @app.post("/discovery/{token}/submit")
    async def discovery_submit(token: str, req: Request):
        form = await req.form()
        answers = {}
        item = get_discovery_by_token(token)
        questions = (item or {}).get("questions") or default_discovery_questions(str((item or {}).get("track") or "general"))
        for question in questions:
            key = f"answer__{question['id']}"
            values = form.getlist(key)
            answers[question["id"]] = values if question.get("type") == "checkboxes" else (values[0] if values else "")
        client_name = str(form.get("client_name") or "")
        client_email = str(form.get("client_email") or "")
        company = str(form.get("company") or "")
        success, message = submit_discovery_response(
            token=token,
            client_name=client_name,
            client_email=client_email,
            company=company,
            answers=answers,
            honeypot=str(form.get("website") or ""),
        )
        values = {f"answer__{key}": value for key, value in answers.items()}
        values.update({"client_name": client_name, "client_email": client_email, "company": company})
        return public_discovery_page(token, message=message, values=values, submitted=success)

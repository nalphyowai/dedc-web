"""Survey experience, sharing the preview renderer."""

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse, JSONResponse
from sqlalchemy.orm import Session
from app.admin_auth import COOKIE_NAME, require_respondent
from app.dependencies import get_db
from app.portal_auth import csrf_token
from app.routers.web.views import templates

router = APIRouter(tags=["survey experience"])


def page(request, name, **context):
    response = templates.TemplateResponse(request=request, name=name, context=context)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Frame-Options"] = "DENY"
    return response





@router.get("/api/session")
def session(account=Depends(require_respondent)):
    return JSONResponse(
        {"id": account.id, "username": account.username},
        headers={"Cache-Control": "no-store"},
    )


@router.get("/survey")
@router.get("/survey/forms/{form_id}")
def survey_page(
    request: Request, form_id: int | None = None, db: Session = Depends(get_db)
):
    try:
        account = require_respondent(request, db)
    except HTTPException:
        return RedirectResponse(
            "/portal", status_code=303, headers={"Cache-Control": "no-store"}
        )
    token = request.cookies[COOKIE_NAME]
    return page(
        request,
        "survey/form.html",
        username=account.username,
        form_id=form_id,
        csrf_token=csrf_token(token),
    )

"""Public university survey: year selection, grouped questions and submission."""
import secrets
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from app.config import settings
from app.crud import university_survey as survey_crud
from app.dependencies import get_survey_connection
from app.routers.web.views import templates
from app.services import survey_drafts
from app.services.survey_formatting import year_view as _year_view

router = APIRouter(tags=["university survey"])

CSRF_COOKIE = "dedc_university_survey"
CSRF_MAX_AGE = 60 * 60 * 8
DRAFT_COOKIE = "dedc_university_draft"
MAX_ITEM_COUNT = 2_147_483_647
MAX_DESCRIPTION_LENGTH = 4_000
UNGROUPED_KEY = "other"


def _page(request, name, context, status_code=200):
    response = templates.TemplateResponse(
        request=request,
        name=name,
        context=context,
        status_code=status_code,
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Frame-Options"] = "DENY"
    return response


def _question_groups(questions, values=None):
    values = values or {}
    groups = {}
    number = 0
    for question in questions:
        number += 1
        key = question["qTID"] if question["qTID"] is not None else UNGROUPED_KEY
        group = groups.get(key)
        if group is None:
            group = {
                "key": key,
                "anchor": f"group-{key}",
                "title": question["qTDetail"] or "အခြား မေးခွန်းများ",
                "description": question["titleDescription"] or "",
                "questions": [],
                "done": 0,
                "total": 0,
                "complete": False,
            }
            groups[key] = group
        group["questions"].append({**question, "number": number})
        group["total"] += 1
        if _is_complete(values.get(question["uQId"], {})):
            group["done"] += 1
    for group in groups.values():
        group["complete"] = group["total"] > 0 and group["done"] == group["total"]
    return list(groups.values())


def _is_complete(value):
    """Mirror the client rule: "မရှိ" completes; "ရှိ" needs count + description."""
    has = str(value.get("has") or "").strip()
    if has == "0":
        return True
    if has != "1":
        return False
    return bool(
        str(value.get("count") or "").strip()
        and str(value.get("description") or "").strip()
    )


def _completed_count(values, questions):
    return sum(
        1
        for question in questions
        if _is_complete(values.get(question["uQId"], {}))
    )


_FIELD_HINTS = (
    ("count", "အရေအတွက်"),
    ("description", "အကြောင်းအရာ"),
    ("radio", "ရှိ/မရှိ"),
)


def _field_errors(errors_by_question):
    """Map server messages onto the field they belong to (one message per field)."""
    field_errors = {}
    for question_id, messages in errors_by_question.items():
        fields = {}
        for message in messages:
            for key, needle in _FIELD_HINTS:
                if needle in message:
                    fields.setdefault(key, message)
                    break
            else:
                fields.setdefault("other", message)
        field_errors[question_id] = fields
    return field_errors


def _global_errors(errors):
    """Keep only messages that are not shown next to a specific field."""
    return [
        error
        for error in errors
        if not error.startswith("မေးခွန်း ")
        and "စာရင်းမှ ရွေးချယ်ပါ" not in error
    ]


def _csrf_value(request):
    existing = request.cookies.get(CSRF_COOKIE, "")
    if existing and len(existing) >= 20:
        return existing, False
    return secrets.token_urlsafe(32), True


def _draft_cookie_path(year_id):
    return f"/surveys/university/{year_id}"


def _draft_token(request):
    token = request.cookies.get(DRAFT_COOKIE, "")
    return token if token else ""


def _set_draft_cookie(response, year_id, token):
    response.set_cookie(
        DRAFT_COOKIE,
        token,
        max_age=survey_drafts.DRAFT_COOKIE_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=settings.PORTAL_COOKIE_SECURE,
        path=_draft_cookie_path(year_id),
    )


def _clear_draft_cookie(response, year_id):
    response.delete_cookie(DRAFT_COOKIE, path=_draft_cookie_path(year_id))


def _draft_form_values(draft_answers, questions):
    values = {}
    for question in questions:
        qid = question["uQId"]
        raw = draft_answers.get(str(qid)) or draft_answers.get(qid) or {}
        has = str(raw.get("has") or "").strip()
        if has not in ("0", "1"):
            has = ""
        count = str(raw.get("count") or "").strip()
        description = str(raw.get("description") or "")
        if has != "1":
            count = ""
            description = ""
        values[qid] = {"has": has, "count": count, "description": description}
    return values


def _merge_values(base, override):
    merged = dict(base or {})
    merged.update(override or {})
    return merged


def _form_values(form, questions):
    values = {}
    for question in questions:
        question_id = question["uQId"]
        values[question_id] = {
            "has": str(form.get(f"has_{question_id}") or ""),
            "count": str(form.get(f"count_{question_id}") or ""),
            "description": str(form.get(f"description_{question_id}") or ""),
        }
    return values


def _validate_submission(form, questions, universities_by_id):
    errors = []
    errors_by_question = {}

    raw_university = str(form.get("uniId") or "").strip()
    try:
        university_id = int(raw_university)
    except (TypeError, ValueError):
        university_id = None
    if university_id is None or university_id not in universities_by_id:
        errors.append("တက္ကသိုလ်ကို စာရင်းမှ ရွေးချယ်ပါ။")

    answers = {}
    for question_number, question in enumerate(questions, start=1):
        question_id = question["uQId"]
        question_errors = []
        raw_has = str(form.get(f"has_{question_id}") or "").strip()
        has_item = raw_has == "1"
        item_count = None
        survey_description = None

        if raw_has not in ("0", "1"):
            question_errors.append("ရှိ/မရှိ ကို ရွေးချယ်ပါ။")
        elif has_item:
            raw_count = str(form.get(f"count_{question_id}") or "").strip()
            try:
                item_count = int(raw_count)
            except (TypeError, ValueError):
                item_count = None
            if item_count is None or item_count < 0:
                question_errors.append("အရေအတွက်ကို မှန်ကန်သော ကိန်းဂဏန်းဖြင့် ဖြည့်ပါ။")
            elif item_count > MAX_ITEM_COUNT:
                question_errors.append("အရေအတွက် ပမာဏ များလွန်းနေပါသည်။")

            survey_description = str(
                form.get(f"description_{question_id}") or ""
            ).strip()
            if not survey_description:
                question_errors.append("အကြောင်းအရာကို ဖြည့်ပါ။")
            elif len(survey_description) > MAX_DESCRIPTION_LENGTH:
                question_errors.append(
                    f"အကြောင်းအရာသည် စာလုံး {MAX_DESCRIPTION_LENGTH} လုံးထက် မကျော်ရပါ။"
                )

        answers[question_id] = {
            "has_item": has_item,
            "item_count": item_count if has_item else None,
            "survey_description": survey_description if has_item else None,
        }
        if question_errors:
            errors_by_question[question_id] = question_errors
            errors.append(f"မေးခွန်း {question_number}: {question_errors[0]}")

    return university_id, answers, errors, errors_by_question


def _render_form(
    request,
    year,
    questions,
    universities,
    values=None,
    selected_university_id=None,
    errors=None,
    errors_by_question=None,
    csrf_token=None,
    set_csrf_cookie=False,
    status_code=200,
    submitted_status=None,
    saved=0,
    skipped=0,
    draft_token=None,
    set_draft_cookie=False,
    submitted_answered_count=0,
):
    values = values or {}
    errors = errors or []
    errors_by_question = errors_by_question or {}
    if csrf_token is None:
        csrf_token, set_csrf_cookie = _csrf_value(request)
    if draft_token is None:
        draft_token = _draft_token(request)
        if not draft_token:
            draft_token = survey_drafts.new_draft_token()
            set_draft_cookie = True

    selected_university = next(
        (
            university
            for university in universities
            if university["uniId"] == selected_university_id
        ),
        None,
    )
    identity_error = any(
        "စာရင်းမှ ရွေးချယ်ပါ" in error for error in errors
    )
    groups = _question_groups(questions, values)
    completed_count = _completed_count(values, questions)
    question_count = len(questions)
    response = _page(
        request,
        "survey/university_form.html",
        {
            "year": _year_view(year),
            "groups": groups,
            "question_count": question_count,
            "completed_count": completed_count,
            "remaining_count": question_count - completed_count,
            "percent": (
                round(completed_count / question_count * 100)
                if question_count
                else 0
            ),
            "universities": universities,
            "selected_university": selected_university,
            "identity_error": identity_error,
            "values": values,
            "errors": errors,
            "global_errors": _global_errors(errors),
            "errors_by_question": errors_by_question,
            "field_errors": _field_errors(errors_by_question),
            "csrf_token": csrf_token,
            "submitted_status": submitted_status,
            "saved": saved,
            "skipped": skipped,
            "draft_token": draft_token,
            "submitted_answered_count": submitted_answered_count,
        },
        status_code=status_code,
    )
    if set_csrf_cookie:
        response.set_cookie(
            CSRF_COOKIE,
            csrf_token,
            max_age=CSRF_MAX_AGE,
            httponly=True,
            samesite="lax",
            secure=settings.PORTAL_COOKIE_SECURE,
            path="/surveys/university",
        )
    if set_draft_cookie and draft_token:
        _set_draft_cookie(response, year["yID"], draft_token)
    return response


@router.get("/surveys/university", response_class=HTMLResponse)
def university_years(
    request: Request, connection=Depends(get_survey_connection)
):
    years = [
        _year_view(year) for year in survey_crud.active_years(connection)
    ]
    return _page(
        request,
        "survey/university_years.html",
        {
            "years": years,
            "unavailable": request.query_params.get("unavailable") == "1",
        },
    )


@router.get("/surveys/university/{year_id}", response_class=HTMLResponse)
def university_survey_form(
    request: Request,
    year_id: int,
    connection=Depends(get_survey_connection),
):
    year = survey_crud.active_year(connection, year_id)
    if not year:
        return RedirectResponse(
            "/surveys/university?unavailable=1", status_code=303
        )

    questions = survey_crud.questions_for_year(connection, year_id)
    if not questions:
        return RedirectResponse(
            "/surveys/university?unavailable=1", status_code=303
        )

    submitted_status = request.query_params.get("status")
    saved = _query_int(request.query_params.get("saved"))
    skipped = _query_int(request.query_params.get("skipped"))
    universities = survey_crud.universities(connection)
    valid_uni_ids = {u["uniId"] for u in universities}

    draft_token = _draft_token(request)
    set_draft_cookie = False
    if not draft_token:
        draft_token = survey_drafts.new_draft_token()
        set_draft_cookie = True
    draft = survey_drafts.get_active_draft(
        connection, draft_token, "university", year_id
    )

    selected_university_id = _query_int(request.query_params.get("org")) or None
    if selected_university_id not in valid_uni_ids:
        selected_university_id = None
    # If no org param, try to restore from token draft (only if that org has no final answers).
    if selected_university_id is None and draft and draft.get("org_id") in valid_uni_ids:
        candidate = draft["org_id"]
        existing = survey_crud.saved_answers(
            connection, candidate, [q["uQId"] for q in questions]
        )
        if not existing:
            selected_university_id = candidate

    values = {}
    submitted_answered_count = 0
    question_ids = [question["uQId"] for question in questions]
    if selected_university_id:
        final_answers = survey_crud.saved_answers(
            connection, selected_university_id, question_ids
        )
        submitted_answered_count = len(final_answers)
        if submitted_answered_count > 0:
            # Final answers exist: show message only, do not prefill or merge draft.
            values = {}
        else:
            # No final answers: reuse org draft if present.
            org_draft = survey_drafts.get_active_draft_for_org(
                connection, "university", year_id, selected_university_id
            )
            if org_draft:
                values = _draft_form_values(org_draft.get("answers", {}), questions)
                if org_draft.get("draft_token"):
                    draft_token = org_draft["draft_token"]
                    set_draft_cookie = True

    return _render_form(
        request,
        year,
        questions,
        universities,
        values=values,
        selected_university_id=selected_university_id,
        submitted_status=submitted_status,
        saved=saved,
        skipped=skipped,
        draft_token=draft_token,
        set_draft_cookie=set_draft_cookie,
        submitted_answered_count=submitted_answered_count,
    )


@router.post("/surveys/university/{year_id}/draft")
async def save_university_draft(
    request: Request,
    year_id: int,
    connection=Depends(get_survey_connection),
):
    year = survey_crud.active_year(connection, year_id)
    if not year:
        return JSONResponse({"ok": False, "error": "unavailable"}, status_code=404)

    try:
        payload = await request.json()
    except Exception:
        return JSONResponse({"ok": False, "error": "invalid_json"}, status_code=400)

    cookie_token = request.cookies.get(CSRF_COOKIE, "")
    header_token = str(request.headers.get("X-CSRF-Token") or "")
    body_token = str(payload.get("csrf_token") or "")
    form_token = header_token or body_token
    if (
        not cookie_token
        or not form_token
        or not secrets.compare_digest(cookie_token, form_token)
    ):
        return JSONResponse({"ok": False, "error": "csrf"}, status_code=400)

    draft_token = _draft_token(request)
    if not draft_token:
        draft_token = str(payload.get("draft_token") or "").strip()
    if not draft_token:
        draft_token = survey_drafts.new_draft_token()

    questions = survey_crud.questions_for_year(connection, year_id)
    question_ids = [q["uQId"] for q in questions]
    universities = survey_crud.universities(connection)
    valid_uni_ids = {u["uniId"] for u in universities}

    raw_org = payload.get("uniId", payload.get("org_id"))
    try:
        org_id = int(raw_org)
    except (TypeError, ValueError):
        org_id = None
    if org_id not in valid_uni_ids:
        existing = survey_drafts.get_active_draft(
            connection, draft_token, "university", year_id
        )
        org_id = existing.get("org_id") if existing else None
    if org_id not in valid_uni_ids:
        return JSONResponse({"ok": False, "error": "invalid_org"}, status_code=400)

    # If final answers already exist, do not store draft.
    final_answers = survey_crud.saved_answers(connection, org_id, question_ids)
    if final_answers:
        survey_drafts.cleanup_org_drafts(connection, "university", year_id, org_id)
        return JSONResponse({"ok": True, "skipped": "already_submitted"})

    incoming = survey_drafts.normalize_answers(payload.get("answers") or {}, question_ids)
    existing = survey_drafts.get_active_draft(
        connection, draft_token, "university", year_id
    )
    existing_answers = existing.get("answers", {}) if existing else {}
    merged = survey_drafts.merge_answers(existing_answers, incoming)

    survey_drafts.save_draft(
        connection,
        draft_token=draft_token,
        survey_type="university",
        year_id=year_id,
        org_id=org_id,
        answers=merged,
    )

    response = JSONResponse(
        {
            "ok": True,
            "draft_token": draft_token,
            "saved_at": survey_drafts._utcnow().isoformat() + "Z",
        }
    )
    _set_draft_cookie(response, year_id, draft_token)
    return response


@router.post("/surveys/university/{year_id}", response_class=HTMLResponse)
async def submit_university_survey(
    request: Request,
    year_id: int,
    connection=Depends(get_survey_connection),
):
    year = survey_crud.active_year(connection, year_id)
    if not year:
        return RedirectResponse(
            "/surveys/university?unavailable=1", status_code=303
        )

    questions = survey_crud.questions_for_year(connection, year_id)
    if not questions:
        return RedirectResponse(
            "/surveys/university?unavailable=1", status_code=303
        )

    universities = survey_crud.universities(connection)
    form = await request.form()
    cookie_token = request.cookies.get(CSRF_COOKIE, "")
    form_token = str(form.get("csrf_token") or "")
    if (
        not cookie_token
        or not form_token
        or not secrets.compare_digest(cookie_token, form_token)
    ):
        values = _form_values(form, questions)
        return _render_form(
            request,
            year,
            questions,
            universities,
            values=values,
            errors=["ဖောင်၏ သက်တမ်းကုန်ဆုံးသွားပါသည်။ ထပ်မံကြိုးစားပါ။"],
            csrf_token=secrets.token_urlsafe(32),
            set_csrf_cookie=True,
            status_code=400,
        )

    universities_by_id = {
        university["uniId"]: university for university in universities
    }
    university_id, answers, errors, errors_by_question = _validate_submission(
        form, questions, universities_by_id
    )
    if errors:
        return _render_form(
            request,
            year,
            questions,
            universities,
            values=_form_values(form, questions),
            selected_university_id=university_id,
            errors=errors,
            errors_by_question=errors_by_question,
            status_code=400,
        )

    saved, skipped = survey_crud.save_answers(
        connection, university_id, questions, answers
    )
    draft_token = _draft_token(request)
    survey_drafts.cleanup_org_drafts(connection, "university", year_id, university_id)

    if saved and skipped:
        status = "partial"
    elif saved:
        status = "saved"
    else:
        status = "already"
    query = urlencode(
        {
            "status": status,
            "saved": saved,
            "skipped": skipped,
            "org": university_id,
        }
    )
    response = RedirectResponse(
        f"/surveys/university/{year_id}?{query}", status_code=303
    )
    if draft_token:
        _clear_draft_cookie(response, year_id)
    return response


def _query_int(value):
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return 0

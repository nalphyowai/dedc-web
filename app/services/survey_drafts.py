"""Database-backed draft storage for public survey forms.

Drafts store incomplete survey answers in MySQL so session cookies remain
small and users can resume work. Draft tokens are random identifiers stored in
a small cookie; survey payloads stay in the database.
"""

from __future__ import annotations

import json
import secrets
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from app.storage.university_survey_schema import survey_draft

DRAFT_COOKIE_MAX_AGE = 60 * 60 * 24 * 30  # 30 days
DRAFT_TOKEN_BYTES = 32
ACTIVE_STATUS = "active"
SUBMITTED_STATUS = "submitted"


def new_draft_token() -> str:
    return secrets.token_urlsafe(DRAFT_TOKEN_BYTES)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _normalize_answer(raw):
    if not isinstance(raw, dict):
        return {"has": "", "count": "", "description": ""}
    has = str(raw.get("has") or "").strip()
    if has not in ("0", "1"):
        has = ""
    count = str(raw.get("count") or "").strip()
    description = str(raw.get("description") or "")
    if has != "1":
        count = ""
        description = ""
    return {"has": has, "count": count, "description": description}


def normalize_answers(raw_answers, allowed_question_ids):
    allowed = {str(qid) for qid in allowed_question_ids}
    answers = {}
    if not isinstance(raw_answers, dict):
        return answers
    for key, value in raw_answers.items():
        qid = str(key).strip()
        if qid not in allowed:
            continue
        answers[qid] = _normalize_answer(value)
    return answers


def merge_answers(existing, incoming):
    merged = dict(existing or {})
    for key, value in (incoming or {}).items():
        merged[str(key)] = _normalize_answer(value)
    return merged


def _loads(raw):
    if not raw:
        return {}
    if isinstance(raw, dict):
        return raw
    try:
        data = json.loads(raw)
    except (TypeError, ValueError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _dumps(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def get_active_draft(connection, draft_token, survey_type, year_id):
    if not draft_token:
        return None
    row = connection.execute(
        select(survey_draft).where(
            survey_draft.c.draft_token == draft_token,
            survey_draft.c.survey_type == survey_type,
            survey_draft.c.year_id == year_id,
            survey_draft.c.status == ACTIVE_STATUS,
        )
    ).mappings().first()
    if not row:
        return None
    data = dict(row)
    data["answers"] = _loads(data.get("answers_json"))
    return data


def get_active_draft_for_org(connection, survey_type, year_id, org_id):
    if not org_id:
        return None
    row = connection.execute(
        select(survey_draft)
        .where(
            survey_draft.c.survey_type == survey_type,
            survey_draft.c.year_id == year_id,
            survey_draft.c.org_id == org_id,
            survey_draft.c.status == ACTIVE_STATUS,
        )
        .order_by(survey_draft.c.updated_at.desc(), survey_draft.c.id.desc())
    ).mappings().first()
    if not row:
        return None
    data = dict(row)
    data["answers"] = _loads(data.get("answers_json"))
    return data


def save_draft(
    connection,
    *,
    draft_token,
    survey_type,
    year_id,
    org_id,
    answers,
):
    now = _utcnow()
    payload = _dumps(answers)
    result = connection.execute(
        update(survey_draft)
        .where(
            survey_draft.c.survey_type == survey_type,
            survey_draft.c.year_id == year_id,
            survey_draft.c.org_id == org_id,
        )
        .values(
            draft_token=draft_token,
            answers_json=payload,
            status=ACTIVE_STATUS,
            updated_at=now,
            submitted_at=None,
        )
    )
    if result.rowcount and result.rowcount > 0:
        return draft_token

    try:
        with connection.begin_nested():
            connection.execute(
                survey_draft.insert().values(
                    draft_token=draft_token,
                    survey_type=survey_type,
                    year_id=year_id,
                    org_id=org_id,
                    answers_json=payload,
                    status=ACTIVE_STATUS,
                    created_at=now,
                    updated_at=now,
                    submitted_at=None,
                )
            )
    except IntegrityError:
        connection.execute(
            update(survey_draft)
            .where(
                survey_draft.c.survey_type == survey_type,
                survey_draft.c.year_id == year_id,
                survey_draft.c.org_id == org_id,
            )
            .values(
                draft_token=draft_token,
                answers_json=payload,
                status=ACTIVE_STATUS,
                updated_at=now,
                submitted_at=None,
            )
        )
    return draft_token


def mark_draft_submitted(connection, draft_token, survey_type, year_id, org_id=None):
    # Delete only the draft for the submitted org. Never delete other org drafts
    # that share the same year/token.
    if org_id:
        cleanup_org_drafts(connection, survey_type, year_id, org_id)
        return
    if not draft_token:
        return
    row = connection.execute(
        select(survey_draft.c.org_id).where(
            survey_draft.c.draft_token == draft_token,
            survey_draft.c.survey_type == survey_type,
            survey_draft.c.year_id == year_id,
            survey_draft.c.status == ACTIVE_STATUS,
        )
    ).first()
    if row and row.org_id:
        cleanup_org_drafts(connection, survey_type, year_id, row.org_id)


def cleanup_org_drafts(connection, survey_type, year_id, org_id):
    if not org_id:
        return
    connection.execute(
        survey_draft.delete().where(
            survey_draft.c.survey_type == survey_type,
            survey_draft.c.year_id == year_id,
            survey_draft.c.org_id == org_id,
        )
    )


def delete_draft(connection, draft_token, survey_type, year_id, org_id=None):
    if org_id:
        cleanup_org_drafts(connection, survey_type, year_id, org_id)
        return
    if not draft_token:
        return
    rows = connection.execute(
        select(survey_draft.c.org_id).where(
            survey_draft.c.draft_token == draft_token,
            survey_draft.c.survey_type == survey_type,
            survey_draft.c.year_id == year_id,
        )
    ).all()
    for row in rows:
        if row.org_id:
            cleanup_org_drafts(connection, survey_type, year_id, row.org_id)

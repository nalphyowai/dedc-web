"""Read-only data for the DEDC survey overview dashboard.

The dashboard is intentionally limited to the native survey tables.  Every
answer row belongs to exactly one organisation and one question, so response
rates are calculated per question and then aggregated.  This avoids the
row-multiplication problem that appears when an organisation is joined to a
survey year without grouping by the question first.
"""

from sqlalchemy import func, or_, select

from app.services.university_reports import year_label
from app.storage import ministry_survey_schema as ministry_schema
from app.storage import university_survey_schema as university_schema


def _percent(answered, expected):
    """Return a safe percentage, or ``None`` when there is no denominator."""
    if not expected:
        return None
    return round(min(100.0, max(0.0, answered * 100.0 / expected)), 1)


def _period(row):
    return {
        "year_id": row["yID"],
        "year_from": row["yearFrom"].isoformat() if row["yearFrom"] else None,
        "year_to": row["yearTo"].isoformat() if row["yearTo"] else None,
        "label": year_label(row["yearFrom"], row["yearTo"]),
    }


def _active_periods(connection):
    """Return published survey periods that contain at least one question."""
    university_years = select(university_schema.uniquestion.c.yID).distinct()
    ministry_years = select(ministry_schema.ministryquestion.c.yID).distinct()
    rows = (
        connection.execute(
            select(
                university_schema.year.c.yID,
                university_schema.year.c.yearFrom,
                university_schema.year.c.yearTo,
            )
            .where(
                university_schema.year.c.status == 1,
                or_(
                    university_schema.year.c.yID.in_(university_years),
                    university_schema.year.c.yID.in_(ministry_years),
                ),
            )
            .order_by(
                func.coalesce(
                    university_schema.year.c.yearTo,
                    university_schema.year.c.yearFrom,
                ).desc(),
                university_schema.year.c.yID.desc(),
            )
        )
        .mappings()
        .all()
    )
    return [_period(row) for row in rows]


def _university_questions(connection, year_id):
    answered = func.count(
        func.distinct(university_schema.unisurvey.c.uniId)
    ).label("answered")
    rows = (
        connection.execute(
            select(
                university_schema.uniquestion.c.uQId.label("question_id"),
                university_schema.uniquestion.c.uQDetail.label("question"),
                university_schema.uniquestion.c.qTID.label("section_id"),
                university_schema.questiontitle.c.qTDetail.label("section"),
                answered,
            )
            .select_from(
                university_schema.uniquestion.outerjoin(
                    university_schema.questiontitle,
                    university_schema.questiontitle.c.qTID
                    == university_schema.uniquestion.c.qTID,
                ).outerjoin(
                    university_schema.unisurvey,
                    university_schema.unisurvey.c.uQId
                    == university_schema.uniquestion.c.uQId,
                )
            )
            .where(university_schema.uniquestion.c.yID == year_id)
            .group_by(
                university_schema.uniquestion.c.uQId,
                university_schema.uniquestion.c.uQDetail,
                university_schema.uniquestion.c.qTID,
                university_schema.questiontitle.c.qTDetail,
            )
            .order_by(
                university_schema.uniquestion.c.qTID,
                university_schema.uniquestion.c.uQId,
            )
        )
        .mappings()
        .all()
    )
    return rows


def _ministry_questions(connection, year_id):
    answered = func.count(
        func.distinct(ministry_schema.ministrysurvey.c.ministryId)
    ).label("answered")
    rows = (
        connection.execute(
            select(
                ministry_schema.ministryquestion.c.mQId.label("question_id"),
                ministry_schema.ministryquestion.c.mQDetail.label("question"),
                ministry_schema.ministryquestion.c.qTID.label("section_id"),
                ministry_schema.questiontitle.c.qTDetail.label("section"),
                answered,
            )
            .select_from(
                ministry_schema.ministryquestion.outerjoin(
                    ministry_schema.questiontitle,
                    ministry_schema.questiontitle.c.qTID
                    == ministry_schema.ministryquestion.c.qTID,
                ).outerjoin(
                    ministry_schema.ministrysurvey,
                    ministry_schema.ministrysurvey.c.mQId
                    == ministry_schema.ministryquestion.c.mQId,
                )
            )
            .where(ministry_schema.ministryquestion.c.yID == year_id)
            .group_by(
                ministry_schema.ministryquestion.c.mQId,
                ministry_schema.ministryquestion.c.mQDetail,
                ministry_schema.ministryquestion.c.qTID,
                ministry_schema.questiontitle.c.qTDetail,
            )
            .order_by(
                ministry_schema.ministryquestion.c.qTID,
                ministry_schema.ministryquestion.c.mQId,
            )
        )
        .mappings()
        .all()
    )
    return rows


def _section_key(section_id):
    return str(section_id) if section_id is not None else "none"


def _graph(rows, eligible):
    """Build the chart contract for one audience and survey period.

    A registered organisation is eligible for every question in its audience
    because the native schema has no per-question assignment table.  Answered
    organisations are counted distinctly, so duplicate answer rows cannot
    inflate the numerator.
    """
    sections = []
    seen_sections = set()
    questions = []

    for row in rows:
        section_id = row["section_id"]
        key = _section_key(section_id)
        title = (row["section"] or "").strip() or "Other questions"
        if key not in seen_sections:
            seen_sections.add(key)
            sections.append(
                {
                    "id": section_id,
                    "key": key,
                    "title": title,
                }
            )

        answered = int(row["answered"] or 0)
        questions.append(
            {
                "id": row["question_id"],
                "text": row["question"],
                "section_id": section_id,
                "section_key": key,
                "section_title": title,
                "answered": answered,
                "eligible": eligible,
                "rate": _percent(answered, eligible),
            }
        )

    answered_total = sum(question["answered"] for question in questions)
    expected_total = sum(question["eligible"] for question in questions)
    return {
        "eligible_organizations": eligible,
        "question_count": len(questions),
        "answered_total": answered_total,
        "expected_total": expected_total,
        "overall_rate": _percent(answered_total, expected_total),
        "sections": sections,
        "questions": questions,
    }


def _empty_graph(eligible=0):
    return {
        "eligible_organizations": int(eligible),
        "question_count": 0,
        "answered_total": 0,
        "expected_total": 0,
        "overall_rate": None,
        "sections": [],
        "questions": [],
        "period": None,
    }


def dashboard_data(db, year_id=None):
    """Return summary counts and question-level rates for the dashboard."""
    connection = db.native
    universities = (
        connection.execute(
            select(func.count()).select_from(university_schema.university)
        ).scalar()
        or 0
    )
    ministries = (
        connection.execute(
            select(func.count()).select_from(ministry_schema.ministry)
        ).scalar()
        or 0
    )

    if not db.layout:
        # The legacy eight-table layout has no native survey period tables.
        return {
            "summary": {
                "universities": int(universities),
                "ministries": int(ministries),
                "university_questions": 0,
                "ministry_questions": 0,
                "total_questions": 0,
                "selected_answered": 0,
                "selected_expected": 0,
                "overall_response_rate": None,
            },
            "periods": [],
            "selected_year_id": None,
            "selected_period": None,
            "university": _empty_graph(universities),
            "ministry": _empty_graph(ministries),
        }

    university_questions = (
        connection.execute(
            select(func.count()).select_from(university_schema.uniquestion)
        ).scalar()
        or 0
    )
    ministry_questions = (
        connection.execute(
            select(func.count()).select_from(ministry_schema.ministryquestion)
        ).scalar()
        or 0
    )
    periods = _active_periods(connection)

    university_year_ids = {
        row["yID"]
        for row in connection.execute(
            select(university_schema.uniquestion.c.yID).distinct()
        )
        .mappings()
        .all()
    }
    ministry_year_ids = {
        row["yID"]
        for row in connection.execute(
            select(ministry_schema.ministryquestion.c.yID).distinct()
        )
        .mappings()
        .all()
    }

    def _year_items(question_year_ids, question_loader, eligible):
        items = []
        # periods are newest-first; chart reads better oldest-first
        for period in reversed(periods):
            if period["year_id"] not in question_year_ids:
                continue
            graph = _graph(question_loader(connection, period["year_id"]), int(eligible))
            items.append(
                {
                    "year_id": period["year_id"],
                    "label": period["label"],
                    "year_from": period["year_from"],
                    "year_to": period["year_to"],
                    "question_count": graph["question_count"],
                    "answered_total": graph["answered_total"],
                    "expected_total": graph["expected_total"],
                    "overall_rate": graph["overall_rate"],
                }
            )
        latest = items[-1] if items else None
        return {
            "eligible_organizations": int(eligible),
            "years": items,
            "question_count": latest["question_count"] if latest else 0,
            "answered_total": latest["answered_total"] if latest else 0,
            "expected_total": latest["expected_total"] if latest else 0,
            "overall_rate": latest["overall_rate"] if latest else None,
            "period": latest and {
                "year_id": latest["year_id"],
                "year_from": latest["year_from"],
                "year_to": latest["year_to"],
                "label": latest["label"],
            },
        }

    university_graph = _year_items(
        university_year_ids, _university_questions, universities
    )
    ministry_graph = _year_items(
        ministry_year_ids, _ministry_questions, ministries
    )

    selected_answered = (
        university_graph["answered_total"] + ministry_graph["answered_total"]
    )
    selected_expected = (
        university_graph["expected_total"] + ministry_graph["expected_total"]
    )

    return {
        "summary": {
            "universities": int(universities),
            "ministries": int(ministries),
            "university_questions": int(university_questions),
            "ministry_questions": int(ministry_questions),
            "total_questions": int(university_questions + ministry_questions),
            "selected_answered": selected_answered,
            "selected_expected": selected_expected,
            "overall_response_rate": _percent(
                selected_answered, selected_expected
            ),
        },
        "periods": periods,
        "selected_year_id": None,
        "selected_period": None,
        "university": university_graph,
        "ministry": ministry_graph,
    }

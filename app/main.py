import logging
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import IntegrityError

from app.admin_auth import AdminAuthorizationMiddleware
from app.config import settings
from app.database import engine
from app.errors import SurveyDatabaseUnavailable
from app.middleware import BodySizeLimitMiddleware, StaticCacheMiddleware
from app.routers import admin, admin_survey_builder, forms
from app.routers.web import (
    dashboard,
    ministry_survey,
    portal,
    survey,
    university_survey,
    views,
)
from app.storage.university_survey_schema import survey_draft

logger = logging.getLogger(__name__)

_is_production = settings.ENV.strip().lower() == "production"
app = FastAPI(
    title="DEDC Survey API",
    docs_url=None if _is_production else "/docs",
    redoc_url=None if _is_production else "/redoc",
    openapi_url=None if _is_production else "/openapi.json",
)
app.add_middleware(AdminAuthorizationMiddleware)
app.add_middleware(BodySizeLimitMiddleware)
app.add_middleware(StaticCacheMiddleware)

BASE_DIR = Path(__file__).resolve().parent.parent
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")

app.include_router(views.router)
app.include_router(university_survey.router)
app.include_router(ministry_survey.router)
app.include_router(portal.router)
app.include_router(dashboard.router)
app.include_router(survey.router)
app.include_router(admin.router)
app.include_router(forms.router)
app.include_router(forms.files_router)
app.include_router(admin_survey_builder.router)


def _migrate_survey_draft(connection):
    dialect = connection.dialect.name
    insp = __import__("sqlalchemy").inspect(connection)
    if "survey_draft" not in insp.get_table_names():
        return
    uniques = insp.get_unique_constraints("survey_draft")
    indexes = insp.get_indexes("survey_draft")
    unique_cols = {tuple(u.get("column_names") or []) for u in uniques}
    index_unique_cols = {
        tuple(i.get("column_names") or [])
        for i in indexes
        if i.get("unique")
    }
    all_unique = unique_cols | index_unique_cols

    # Drop old unique on draft_token alone.
    if ("draft_token",) in all_unique:
        for u in uniques:
            if tuple(u.get("column_names") or []) == ("draft_token",) and u.get("name"):
                if dialect == "mysql":
                    connection.exec_driver_sql(
                        f"ALTER TABLE survey_draft DROP INDEX `{u['name']}`"
                    )
                else:
                    connection.exec_driver_sql(
                        f'DROP INDEX IF EXISTS "{u["name"]}"'
                    )
        for i in indexes:
            if i.get("unique") and tuple(i.get("column_names") or []) == ("draft_token",) and i.get("name"):
                if dialect == "mysql":
                    connection.exec_driver_sql(
                        f"ALTER TABLE survey_draft DROP INDEX `{i['name']}`"
                    )
                else:
                    connection.exec_driver_sql(
                        f'DROP INDEX IF EXISTS "{i["name"]}"'
                    )

    # Add unique on (survey_type, year_id, org_id) if missing.
    if ("survey_type", "year_id", "org_id") not in all_unique:
        # Remove duplicates keeping newest active row per org.
        if dialect == "mysql":
            connection.exec_driver_sql(
                """
                DELETE d1 FROM survey_draft d1
                JOIN survey_draft d2
                  ON d1.survey_type=d2.survey_type
                 AND d1.year_id=d2.year_id
                 AND d1.org_id=d2.org_id
                 AND (d1.updated_at < d2.updated_at OR (d1.updated_at = d2.updated_at AND d1.id < d2.id))
                """
            )
            connection.exec_driver_sql(
                "ALTER TABLE survey_draft ADD UNIQUE INDEX uq_survey_draft_org (survey_type, year_id, org_id)"
            )
        else:
            connection.exec_driver_sql(
                """
                DELETE FROM survey_draft
                WHERE id NOT IN (
                    SELECT MAX(id) FROM survey_draft
                    GROUP BY survey_type, year_id, org_id
                )
                """
            )
            connection.exec_driver_sql(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_survey_draft_org ON survey_draft (survey_type, year_id, org_id)"
            )


@app.on_event("startup")
def ensure_survey_draft_table():
    try:
        survey_draft.create(engine, checkfirst=True)
        with engine.begin() as connection:
            _migrate_survey_draft(connection)
    except Exception:
        logger.exception("Failed to ensure survey_draft table")


@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.exception_handler(IntegrityError)
async def constraint_conflict(request: Request, error: IntegrityError):
    return JSONResponse(
        {
            "detail": "This change conflicts with an existing or protected record. Reload and try again."
        },
        status_code=409,
        headers={"Cache-Control": "no-store"},
    )


@app.exception_handler(SurveyDatabaseUnavailable)
async def survey_database_unavailable(
    request: Request, error: SurveyDatabaseUnavailable
):
    response = views.templates.TemplateResponse(
        request=request,
        name="survey/database_unavailable.html",
        status_code=503,
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Retry-After"] = "5"
    return response

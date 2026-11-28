"""SQLAlchemy Core tables for the public university survey.

The live DEDC database extended the original eight-table model with ``year``,
``questiontitle`` and year/question links. These definitions mirror only the
tables the public university survey reads or writes. The ``year`` and
``questiontitle`` tables are shared with the ministry survey schema.
"""
from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    SmallInteger,
    String,
    Table,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects import mysql

metadata = MetaData()

year = Table(
    "year",
    metadata,
    Column("yID", Integer, primary_key=True, autoincrement=True),
    Column("yearFrom", Date),
    Column("yearTo", Date),
    Column("status", SmallInteger, server_default="1"),
)

questiontitle = Table(
    "questiontitle",
    metadata,
    Column("qTID", Integer, primary_key=True, autoincrement=True),
    Column("qTDetail", Text, nullable=False),
    Column("description", Text),
)

university = Table(
    "university",
    metadata,
    Column("uniId", Integer, primary_key=True, autoincrement=True),
    Column("uniType", String(100), nullable=False),
    Column("uniName", String(255), nullable=False, unique=True),
)

uniquestion = Table(
    "uniquestion",
    metadata,
    Column("uQId", Integer, primary_key=True, autoincrement=True),
    Column("uQDetail", Text, nullable=False),
    Column("qTID", ForeignKey("questiontitle.qTID", onupdate="CASCADE")),
    Column("yID", ForeignKey("year.yID", onupdate="CASCADE"), nullable=False),
)

unisurvey = Table(
    "unisurvey",
    metadata,
    Column("uniSurveyId", Integer, primary_key=True, autoincrement=True),
    Column(
        "uniId",
        ForeignKey("university.uniId", onupdate="CASCADE"),
        nullable=False,
    ),
    Column(
        "uQId",
        ForeignKey("uniquestion.uQId", onupdate="CASCADE"),
        nullable=False,
    ),
    Column("hasItem", Boolean, nullable=False),
    Column("itemCount", Integer),
    Column("surveyDescription", Text),
    Column("remark", Text),
    Column("submittedAt", DateTime, nullable=False, server_default=func.current_timestamp()),
    Column("updatedAt", DateTime),
)

survey_draft = Table(
    "survey_draft",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("draft_token", String(64), nullable=False),
    Column("survey_type", String(20), nullable=False),
    Column("year_id", Integer, nullable=False),
    Column("org_id", Integer, nullable=False),
    Column(
        "answers_json",
        Text().with_variant(mysql.LONGTEXT, "mysql"),
        nullable=False,
        server_default="{}",
    ),
    Column("status", String(20), nullable=False, server_default="active"),
    Column("created_at", DateTime, nullable=False, server_default=func.current_timestamp()),
    Column(
        "updated_at",
        DateTime,
        nullable=False,
        server_default=func.current_timestamp(),
        onupdate=func.current_timestamp(),
    ),
    Column("submitted_at", DateTime),
    UniqueConstraint("survey_type", "year_id", "org_id", name="uq_survey_draft_org"),
    Index("ix_survey_draft_lookup", "survey_type", "year_id", "org_id", "status"),
    Index("ix_survey_draft_updated_at", "updated_at"),
)

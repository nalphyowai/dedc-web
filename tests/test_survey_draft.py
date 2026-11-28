import json
import unittest
from datetime import date
from http.cookies import SimpleCookie
from urllib.parse import urlsplit

from fastapi import FastAPI
from sqlalchemy import create_engine, select
from sqlalchemy.pool import StaticPool

from app.dependencies import get_survey_connection
from app.routers.web import ministry_survey, university_survey
from app.storage import ministry_survey_schema
from app.storage import university_survey_schema as survey_schema


class DraftClient:
    def __init__(self, app):
        self.app = app
        self.cookies = SimpleCookie()

    async def request(self, method, path, *, form=None, json_body=None, headers=None):
        parsed = urlsplit(path)
        body = b""
        req_headers = [(b"host", b"testserver")]
        if json_body is not None:
            body = json.dumps(json_body).encode("utf-8")
            req_headers.append((b"content-type", b"application/json"))
        elif form is not None:
            from urllib.parse import urlencode

            body = urlencode(form).encode()
            req_headers.append((b"content-type", b"application/x-www-form-urlencoded"))
        req_headers.append((b"content-length", str(len(body)).encode()))
        for k, v in (headers or {}).items():
            req_headers.append((k.lower().encode(), str(v).encode()))
        if self.cookies:
            cookie_header = "; ".join(
                f"{item.key}={item.value}" for item in self.cookies.values()
            )
            req_headers.append((b"cookie", cookie_header.encode()))

        messages = []
        response = {"body": b""}

        async def receive():
            if messages:
                return {"type": "http.request", "body": b"", "more_body": False}
            messages.append(True)
            return {"type": "http.request", "body": body, "more_body": False}

        async def send(message):
            if message["type"] == "http.response.start":
                response["status"] = message["status"]
                response["headers"] = {}
                response["set_cookies"] = []
                for k, v in message["headers"]:
                    key = k.decode().lower()
                    val = v.decode()
                    if key == "set-cookie":
                        response["set_cookies"].append(val)
                    else:
                        response["headers"][key] = val
            elif message["type"] == "http.response.body":
                response["body"] += message.get("body", b"")

        await self.app(
            {
                "type": "http",
                "http_version": "1.1",
                "method": method,
                "path": parsed.path,
                "raw_path": parsed.path.encode(),
                "query_string": (parsed.query or "").encode(),
                "headers": req_headers,
                "client": ("testclient", 50000),
                "server": ("testserver", 80),
                "scheme": "http",
            },
            receive,
            send,
        )
        for raw_cookie in response.get("set_cookies", []):
            self.cookies.load(raw_cookie)
        return response

    async def get(self, path):
        return await self.request("GET", path)

    async def post_json(self, path, payload, headers=None):
        return await self.request("POST", path, json_body=payload, headers=headers)

    async def post_form(self, path, data):
        return await self.request("POST", path, form=data)

    @property
    def cookie_header(self):
        return "; ".join(f"{k}={m.value}" for k, m in self.cookies.items())


class SurveyDraftTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        survey_schema.metadata.create_all(self.engine)

        self.app = FastAPI()
        self.app.include_router(university_survey.router)
        self.app.include_router(ministry_survey.router)

        def override_connection():
            with self.engine.begin() as connection:
                yield connection

        self.app.dependency_overrides[get_survey_connection] = override_connection
        self.client = DraftClient(self.app)

    async def asyncTearDown(self):
        self.app.dependency_overrides.clear()
        self.engine.dispose()

    def seed_university(self):
        with self.engine.begin() as connection:
            year_id = connection.execute(
                survey_schema.year.insert().values(
                    yearFrom=date(2026, 1, 1), yearTo=date(2026, 12, 31), status=1
                )
            ).inserted_primary_key[0]
            title_id = connection.execute(
                survey_schema.questiontitle.insert().values(qTDetail="အုပ်စု")
            ).inserted_primary_key[0]
            q1 = connection.execute(
                survey_schema.uniquestion.insert().values(
                    uQDetail="မေးခွန်း ၁", qTID=title_id, yID=year_id
                )
            ).inserted_primary_key[0]
            q2 = connection.execute(
                survey_schema.uniquestion.insert().values(
                    uQDetail="မေးခွန်း ၂", qTID=title_id, yID=year_id
                )
            ).inserted_primary_key[0]
            uni_id = connection.execute(
                survey_schema.university.insert().values(
                    uniName="ရန်ကုန်တက္ကသိုလ်", uniType="public"
                )
            ).inserted_primary_key[0]
        return year_id, [q1, q2], uni_id

    def seed_ministry(self):
        with self.engine.begin() as connection:
            year_id = connection.execute(
                survey_schema.year.insert().values(
                    yearFrom=date(2026, 1, 1), yearTo=date(2026, 12, 31), status=1
                )
            ).inserted_primary_key[0]
            title_id = connection.execute(
                survey_schema.questiontitle.insert().values(qTDetail="အုပ်စု")
            ).inserted_primary_key[0]
            q1 = connection.execute(
                ministry_survey_schema.ministryquestion.insert().values(
                    mQDetail="မေးခွန်း ၁", qTID=title_id, yID=year_id
                )
            ).inserted_primary_key[0]
            org_id = connection.execute(
                ministry_survey_schema.ministry.insert().values(ministryName="ဝန်ကြီးဌာန")
            ).inserted_primary_key[0]
        return year_id, [q1], org_id

    async def test_university_draft_save_resume_and_submit_clears(self):
        year_id, [q1, q2], uni_id = self.seed_university()
        page = await self.client.get(f"/surveys/university/{year_id}")
        self.assertEqual(page["status"], 200)
        csrf = self.client.cookies["dedc_university_survey"].value

        draft_res = await self.client.post_json(
            f"/surveys/university/{year_id}/draft",
            {
                "csrf_token": csrf,
                "uniId": uni_id,
                "answers": {
                    str(q1): {"has": "1", "count": "2", "description": "draft desc"},
                },
            },
        )
        self.assertEqual(draft_res["status"], 200)
        body = json.loads(draft_res["body"])
        self.assertTrue(body["ok"])
        self.assertIn("dedc_university_draft", self.client.cookie_header)

        # Resume: GET should prefill from draft
        resumed = await self.client.get(f"/surveys/university/{year_id}")
        html = resumed["body"].decode("utf-8")
        self.assertIn("draft desc", html)
        self.assertIn('value="2"', html)

        # Draft stored in DB, not in cookie payload
        self.assertLess(len(self.client.cookies["dedc_university_draft"].value), 200)
        with self.engine.begin() as connection:
            rows = connection.execute(select(survey_schema.survey_draft)).mappings().all()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["status"], "active")

        # Final submit
        submit = await self.client.post_form(
            f"/surveys/university/{year_id}",
            {
                "csrf_token": csrf,
                "uniId": str(uni_id),
                f"has_{q1}": "1",
                f"count_{q1}": "2",
                f"description_{q1}": "draft desc",
                f"has_{q2}": "0",
                f"count_{q2}": "",
                f"description_{q2}": "",
            },
        )
        self.assertEqual(submit["status"], 303, submit["body"][:500])
        with self.engine.begin() as connection:
            drafts = connection.execute(select(survey_schema.survey_draft)).mappings().all()
            answers = connection.execute(select(survey_schema.unisurvey)).mappings().all()
        self.assertEqual(len(answers), 2)
        self.assertEqual(len(drafts), 0)

    async def test_draft_requires_valid_csrf_and_org(self):
        year_id, [q1, _], uni_id = self.seed_university()
        await self.client.get(f"/surveys/university/{year_id}")
        bad_csrf = await self.client.post_json(
            f"/surveys/university/{year_id}/draft",
            {"csrf_token": "bad", "uniId": uni_id, "answers": {str(q1): {"has": "0"}}},
        )
        self.assertEqual(bad_csrf["status"], 400)

        csrf = self.client.cookies["dedc_university_survey"].value
        bad_org = await self.client.post_json(
            f"/surveys/university/{year_id}/draft",
            {"csrf_token": csrf, "uniId": 9999, "answers": {str(q1): {"has": "0"}}},
        )
        self.assertEqual(bad_org["status"], 400)

    async def test_ministry_draft_save_and_resume(self):
        year_id, [q1], org_id = self.seed_ministry()
        page = await self.client.get(f"/surveys/ministry/{year_id}")
        csrf = self.client.cookies["dedc_ministry_survey"].value
        res = await self.client.post_json(
            f"/surveys/ministry/{year_id}/draft",
            {
                "csrf_token": csrf,
                "ministryId": org_id,
                "answers": {str(q1): {"has": "1", "count": "5", "description": "min draft"}},
            },
        )
        self.assertEqual(res["status"], 200)
        resumed = await self.client.get(f"/surveys/ministry/{year_id}")
        self.assertIn("min draft", resumed["body"].decode("utf-8"))

    async def test_submit_one_org_does_not_delete_other_org_drafts_same_year(self):
        year_id, [q1, q2], uni_id1 = self.seed_university()
        with self.engine.begin() as connection:
            uni_id2 = connection.execute(
                survey_schema.university.insert().values(
                    uniName="မန္တလေးတက္ကသိုလ်", uniType="public"
                )
            ).inserted_primary_key[0]

        page = await self.client.get(f"/surveys/university/{year_id}")
        self.assertEqual(page["status"], 200)
        csrf = self.client.cookies["dedc_university_survey"].value

        res1 = await self.client.post_json(
            f"/surveys/university/{year_id}/draft",
            {
                "csrf_token": csrf,
                "uniId": uni_id1,
                "answers": {str(q1): {"has": "1", "count": "1", "description": "uni1 draft"}},
            },
        )
        self.assertEqual(res1["status"], 200)

        res2 = await self.client.post_json(
            f"/surveys/university/{year_id}/draft",
            {
                "csrf_token": csrf,
                "uniId": uni_id2,
                "answers": {str(q1): {"has": "1", "count": "2", "description": "uni2 draft"}},
            },
        )
        self.assertEqual(res2["status"], 200)

        with self.engine.begin() as connection:
            drafts = connection.execute(select(survey_schema.survey_draft)).mappings().all()
        self.assertEqual(len(drafts), 2)

        submit = await self.client.post_form(
            f"/surveys/university/{year_id}",
            {
                "csrf_token": csrf,
                "uniId": str(uni_id1),
                f"has_{q1}": "1",
                f"count_{q1}": "1",
                f"description_{q1}": "uni1 final",
                f"has_{q2}": "0",
                f"count_{q2}": "",
                f"description_{q2}": "",
            },
        )
        self.assertEqual(submit["status"], 303, submit["body"][:500])

        with self.engine.begin() as connection:
            drafts = connection.execute(
                select(survey_schema.survey_draft).where(
                    survey_schema.survey_draft.c.year_id == year_id,
                    survey_schema.survey_draft.c.survey_type == "university",
                )
            ).mappings().all()
        self.assertEqual(len(drafts), 1)
        self.assertEqual(drafts[0]["org_id"], uni_id2)
        self.assertEqual(drafts[0]["status"], "active")

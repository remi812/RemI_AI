import os
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.accounts import send_code
from app.main import app
from app.pilot_db import open_database
from pilot_acceptance import checked, profile


class MailConfigurationTests(unittest.TestCase):
    def test_bad_port_reports_delivery_failure(self):
        with patch.dict(os.environ, REMI_SMTP_HOST="127.0.0.1", REMI_SMTP_FROM="from@example.invalid",
                        REMI_SMTP_PORT="invalid"):
            with self.assertLogs("remi", level="WARNING") as logs, self.assertRaises(HTTPException) as cm:
                send_code("user@example.invalid", "sample-code", "Проверка")
        self.assertEqual(cm.exception.status_code, 503)
        self.assertIn("ValueError", logs.output[0])
        self.assertNotIn("sample-code", logs.output[0])
        self.assertNotIn("example.invalid", logs.output[0])


@unittest.skipUnless(os.getenv("REMI_RUN_DB_TESTS") == "1" and os.getenv("PGDATABASE", "").endswith("_demo"),
                     "Нужна синтетическая база с учебными допусками")
class FeedbackTests(unittest.TestCase):
    def test_alias_at_registration(self):
        client, auth = profile("  Маша-Сокол 7  ")
        self.assertEqual(checked(client.get("/api/account/me"))["alias"], "Маша-Сокол 7")
        for alias in ("   ", "Имя\nученика", "Имя\u202e", "123_ХУЙ!"):
            with self.subTest(alias=alias):
                response = TestClient(app).post("/api/account/register", json=dict(auth, alias=alias))
                self.assertEqual(response.status_code, 422)

    def test_tau_orientation_requires_three_different_answers(self):
        client, _ = profile("Вводная ТАУ")
        with open_database() as db:
            discipline = db.execute("SELECT discipline_id FROM disciplines WHERE name=%s",
                                    ("Теория автоматического управления",)).fetchone()["discipline_id"]
            url = f"/api/maps/{discipline}"
            topics = checked(client.get(url))["topics"]
            self.assertEqual(len(topics), 6)
            for slug, topic in topics.items():
                with self.subTest(topic=slug):
                    summary = topic["orientation"]
                    self.assertGreaterEqual(summary["total"], 3)
                    seen = set()
                    for i in range(summary["total"]):
                        version = summary["next"]["question_version_id"]
                        self.assertNotIn(version, seen)
                        seen.add(version)
                        key = db.execute("SELECT expected_answer FROM question_versions WHERE question_version_id=%s",
                                         (version,)).fetchone()["expected_answer"]
                        body = {"version": version, "action": "answer", "value": key}
                        endpoint = f"{url}/{slug}/orientation"
                        summary = checked(client.post(endpoint, json=body))["orientation"]
                        if i == 0:
                            self.assertEqual(checked(client.post(endpoint, json=body))["orientation"], summary)
                        if i + 1 < summary["total"]:
                            self.assertEqual(summary["outcome"], "insufficient")
                    self.assertEqual(summary["outcome"], "passed")

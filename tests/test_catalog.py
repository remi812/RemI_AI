"""Проверки HTTP-каталога; интеграционные проверки требуют отдельной тестовой БД."""

import os
import unittest
from unittest.mock import patch

import psycopg
from fastapi.testclient import TestClient

from app.accounts import database
from app.main import app


client = TestClient(app)


class CatalogTests(unittest.TestCase):
    def test_home_page_and_static_assets(self):
        self.assertEqual(client.get("/").status_code, 200)
        self.assertIn("RemI AI", client.get("/").text)
        self.assertEqual(client.get("/static/app.js").status_code, 200)

    def test_connection_failure_does_not_expose_details(self):
        with patch("app.main.open_database", side_effect=psycopg.OperationalError("private connection details")):
            for endpoint in ("/api/disciplines", "/api/disciplines/1/topics", "/api/disciplines/1/resources"):
                response = client.get(endpoint)
                self.assertEqual(response.status_code, 503)
                self.assertNotIn("private connection details", response.text)

    def test_throttled_registration_closes_http11_connection(self):
        # Admission rejects the request before registration needs a database.
        with patch.dict(app.dependency_overrides, {database: lambda: None}):
            with patch("app.auth_limits._slots") as slots:
                slots.acquire.return_value = False
                response = client.post("/api/account/register", json={
                    "email": "rc1@example.invalid", "alias": "RC1", "password": "example-only",
                })
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.headers["retry-after"], "5")
        self.assertEqual(response.headers.get("connection"), "close")
        self.assertNotEqual(client.get("/livez").headers.get("connection"), "close")

    def test_non_integer_discipline_is_rejected(self):
        self.assertEqual(client.get("/api/disciplines/not-an-id/topics").status_code, 422)

    @unittest.skipUnless(os.environ.get("REMI_RUN_DB_TESTS") == "1", "Нужна отдельная тестовая база")
    def test_reads_disciplines_and_topics_from_postgresql(self):
        response = client.get("/api/disciplines")
        self.assertEqual(response.status_code, 200)
        disciplines = response.json()["disciplines"]
        self.assertEqual(len(disciplines), 3)
        self.assertNotIn("Моделирование систем", [d["name"] for d in disciplines])
        modeling = client.get("/api/overview/modeling")
        self.assertEqual(modeling.status_code, 200)
        self.assertEqual(modeling.json()["goal"], "Распознавать математическую модель")
        math = next(d for d in disciplines if d["name"] == "Высшая математика")
        self.assertGreaterEqual(math["topic_count"], 7)
        topics = client.get(f"/api/disciplines/{math['discipline_id']}/topics")
        self.assertEqual(topics.status_code, 200)
        self.assertIn("Производные", [topic["name"] for topic in topics.json()["topics"]])
        self.assertEqual(client.get("/api/disciplines/999999/topics").status_code, 404)


if __name__ == "__main__":
    unittest.main()

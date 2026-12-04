import os
import secrets
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.accounts import digest
from app.main import app
from app.pilot_db import open_database
from pilot_acceptance import checked, profile


def new_email():
    return secrets.token_hex(12) + "@example.invalid"


@unittest.skipUnless(os.getenv("REMI_RUN_DB_TESTS") == "1" and os.getenv("PGDATABASE", "").endswith("_demo"),
                     "Требуется синтетическая база")
class ProfileChanges(unittest.TestCase):
    def setUp(self):
        self.client, self.auth = profile("Ученик")
        self.target = new_email()

    def post(self, path, **body):
        return self.client.post("/api/account/" + path, json=body)

    def test_password_and_sessions(self):
        other = TestClient(app)
        checked(other.post("/api/account/login", json=self.auth))
        password = secrets.token_urlsafe(24)
        self.assertEqual(self.post("password", old_password=password, password=password).status_code, 400)
        checked(other.get("/api/account/me"))
        checked(self.post("password", old_password=self.auth["password"], password=password))
        checked(self.client.get("/api/account/me"))
        self.assertEqual(other.get("/api/account/me").status_code, 401)
        self.assertEqual(self.post("login", **self.auth).status_code, 401)
        checked(self.post("login", email=self.auth["email"], password=password))

    def test_email_bound_to_account_one_use_and_replacement(self):
        body = {"email": self.target.upper(), "old_password": self.auth["password"]}
        with patch("app.accounts.send_code") as send:
            checked(self.post("email", **body))
            first = send.call_args.args[1]
            checked(self.post("email", **body))
            address, token, _ = send.call_args.args
            self.assertEqual(address, self.target)
        other, _ = profile("Другой ученик")
        self.assertEqual(other.post("/api/account/email/confirm", json={"token": token}).status_code, 400)
        self.assertEqual(self.post("email/confirm", token=first).status_code, 400)
        self.assertEqual(checked(self.client.get("/api/account/me"))["email"], self.auth["email"])
        checked(self.post("email/confirm", token=token))
        self.assertEqual(self.post("email/confirm", token=token).status_code, 400)
        self.assertEqual(self.post("login", **self.auth).status_code, 401)
        checked(self.post("login", email=self.target, password=self.auth["password"]))

    def test_expiry_delivery_failure_and_conflict(self):
        body = {"email": self.target, "old_password": self.auth["password"]}
        with patch("app.accounts.send_code", side_effect=HTTPException(503, "Ошибка доставки")):
            self.assertEqual(self.post("email", **body).status_code, 503)
        with open_database() as db:
            self.assertIsNone(db.execute("SELECT 1 FROM profile_email_changes WHERE new_email=%s",
                                         (self.target,)).fetchone())
        with patch("app.accounts.send_code") as send:
            self.assertEqual(self.post("email", **dict(body, old_password=secrets.token_urlsafe())).status_code, 400)
            send.assert_not_called()
            checked(self.post("email", **body))
            token = send.call_args.args[1]
            with open_database() as db:
                row = db.execute("""DELETE FROM profile_email_changes WHERE new_email=%s
                    RETURNING student_id,digest,extract(epoch FROM expires_at-now()) AS ttl""",
                    (self.target,)).fetchone()
                self.assertEqual(row["digest"], digest(token))
                self.assertLessEqual(row["ttl"], 900)
                self.assertGreater(row["ttl"], 840)
                db.execute("INSERT INTO profile_email_changes VALUES (%s,%s,%s,now()-interval '1 second')",
                           (row["student_id"], self.target, row["digest"]))
            self.assertEqual(self.post("email/confirm", token=token).status_code, 400)
            checked(self.post("email", **body))
            checked(TestClient(app).post("/api/account/register", json=dict(self.auth,email=self.target)))
            self.assertEqual(self.post("email/confirm", token=send.call_args.args[1]).status_code, 409)
            self.assertEqual(checked(self.client.get("/api/account/me"))["email"], self.auth["email"])

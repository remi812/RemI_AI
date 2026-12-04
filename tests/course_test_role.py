"""Grant a role to a generated test profile using the operator of a local synthetic database."""
import os
import sys
import uuid
from unittest.mock import patch

from app.pilot_db import open_database


def grant_test_moderator(address):
    if (os.getenv("PGHOST") != "127.0.0.1" or not os.getenv("PGDATABASE", "").endswith("_demo")
            or not address.endswith("@example.invalid")):
        raise RuntimeError("Для тестового допуска нужна локальная синтетическая база и тестовый профиль.")
    uuid.UUID(address.removeprefix("pilot-").split("@")[0])
    with patch.dict(os.environ, PGUSER=os.getenv("REMI_TEST_OPERATOR") or os.environ["PGUSER"]):
        with open_database() as db:
            row = db.execute("""INSERT INTO moderators(student_id,display_name,email)
                SELECT student_id,display_name,email FROM students WHERE email=%s RETURNING moderator_id""",
                (address,)).fetchone()
            assert row


if __name__ == "__main__":
    grant_test_moderator(sys.stdin.read().strip())

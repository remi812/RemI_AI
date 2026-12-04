"""Exercise both commit orders using two runtime transactions against a dedicated demo clone."""
import os
import time
from concurrent.futures import ThreadPoolExecutor
from fastapi import HTTPException
from app import adaptive, moderation
from app.pilot_db import open_database
from pilot_acceptance import checked, profile, NOTE

def race(review_first):
    client,auth = profile("Конкурентная проверка")
    issue = checked(client.post("/api/learn/control/start",json={}))
    version = issue["question"]["question_version_id"]
    sid = issue["session_id"]
    decision = moderation.Review(decision="rejected",note=NOTE)
    with open_database() as observer, open_database() as first, open_database() as second:
        observer.autocommit = True
        mod = observer.execute("SELECT moderator_id FROM moderators WHERE email LIKE '%@example.invalid' ORDER BY moderator_id LIMIT 1").fetchone()["moderator_id"]
        student = observer.execute("SELECT student_id FROM students WHERE email=%s",(auth["email"],)).fetchone()
        payload = adaptive.Answer(version=version,value="0")
        def answer(db):
            return adaptive.answer(sid,payload,student,db)
        def revoke(db):
            return moderation.review("questions",version,decision,mod,db)
        lead,follow = (revoke,answer) if review_first else (answer,revoke)
        try:
            lead(first)
            with ThreadPoolExecutor(1) as pool:
                task = pool.submit(follow,second)
                try:
                    deadline = time.monotonic()+3
                    while not observer.execute("SELECT %s=ANY(pg_blocking_pids(%s)) AS waiting",
                                               (first.info.backend_pid,second.info.backend_pid)).fetchone()["waiting"]:
                        if task.done() or time.monotonic()>deadline:
                            raise AssertionError("Second transaction did not wait for the first")
                        time.sleep(.015)
                finally:
                    first.commit()
                try:
                    task.result(timeout=5)
                    assert not review_first
                    second.commit()
                except HTTPException as error:
                    assert review_first and error.status_code==409
                    second.rollback()
            count = observer.execute("SELECT count(*) AS n FROM student_answers WHERE session_id=%s AND question_version_id=%s",
                                     (sid,version)).fetchone()["n"]
            assert count==int(not review_first)
            assert not observer.execute("SELECT 1 FROM approved_pilot_questions WHERE question_version_id=%s",(version,)).fetchone()
            res = checked(client.post("/api/learn/control/start",json={}))
            assert res["question"]["question_version_id"]!=version
            print("review_first",review_first,"saved_answers",count,"new_version",True)
        finally:
            first.rollback()
            second.rollback()
            moderation.review("questions",version,moderation.Review(decision="approved",note=NOTE),mod,first)

if __name__=="__main__":
    if not os.environ["PGDATABASE"].endswith("_demo") or os.environ["PGHOST"]!="127.0.0.1":
        raise SystemExit("Use a local, disposable, synthetically approved demo clone")
    with open_database() as db:
        row=db.execute("""SELECT rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls AS elevated,
            has_schema_privilege(current_user,'remi_project','CREATE') AS create_schema_objects,
            has_table_privilege(current_user,'moderators','INSERT') AS grant_moderator,
            has_table_privilege(current_user,'release_catalog','UPDATE') AS release_write,
            has_table_privilege(current_user,'student_answers','DELETE') AS delete_answers,
            has_column_privilege(current_user,'question_versions','expected_answer','UPDATE') AS edit_key
            FROM pg_roles WHERE rolname=current_user""").fetchone()
        assert not any(row.values()),row
    race(True)
    race(False)

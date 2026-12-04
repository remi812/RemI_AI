"""Operator-only erasure after a verified support request. Default is a preview."""
import argparse
from app.pilot_db import open_database

def retire(db,student):
    user = db.execute("SELECT student_id FROM students WHERE student_id=%s FOR UPDATE",(student,)).fetchone()
    if not user or db.execute("SELECT 1 FROM moderators WHERE student_id=%s",(student,)).fetchone():
        raise ValueError("Нужен существующий профиль ученика.")
    for statement in (
        "DELETE FROM route_step_resources WHERE route_step_id IN (SELECT route_step_id FROM route_steps JOIN learning_routes USING(route_id) WHERE student_id=%s)",
        "DELETE FROM route_steps WHERE route_id IN (SELECT route_id FROM learning_routes WHERE student_id=%s)",
        "DELETE FROM learning_routes WHERE student_id=%s",
        "DELETE FROM estimate_evidence WHERE estimate_id IN (SELECT estimate_id FROM mastery_estimates WHERE student_id=%s)",
        "DELETE FROM mastery_estimates WHERE student_id=%s",
        "DELETE FROM pilot_issues WHERE student_id=%s",
        "DELETE FROM student_answers WHERE session_id IN (SELECT session_id FROM diagnostic_sessions WHERE student_id=%s)",
        "DELETE FROM diagnostic_sessions WHERE student_id=%s",
        "DELETE FROM profile_recovery WHERE student_id=%s",
        "DELETE FROM web_tokens WHERE student_id=%s",
        "DELETE FROM students WHERE student_id=%s",
    ):
        db.execute(statement,(student,))

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--student-id",type=int,required=True)
    parser.add_argument("--apply",action="store_true")
    args=parser.parse_args()
    with open_database() as db, db.transaction(force_rollback=not args.apply):
        retire(db,args.student_id)
        print("Удаление выполнено." if args.apply else "Проверка успешна. Транзакция будет отменена.")

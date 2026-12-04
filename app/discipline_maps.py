"""Discipline maps share the authenticated learner's existing competency evidence."""
from collections import defaultdict
import os
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app.accounts import COOKIE, DB, owner
from app.adaptive import profile_estimates
from app.catalog_routes import PILOTS
from app.orientation import PARENTS

router = APIRouter(prefix="/api/maps")


def related_route(node, current):
    for slug, cfg in PILOTS.items():
        if cfg["topic"] == node["topic"] and slug != current and slug != "modeling":
            return {"slug": slug, "topic": cfg["topic"], "discipline": cfg["discipline"]}
    return None


@router.get("/{discipline_id}")
def discipline_map(discipline_id: int, request: Request, response: Response, db=DB):
    response.headers["Cache-Control"] = "private, no-store"
    discipline = db.execute("SELECT name FROM disciplines WHERE discipline_id=%s AND is_active",
                            (discipline_id,)).fetchone()
    if not discipline:
        raise HTTPException(404, "Дисциплина не найдена.")
    uid = None
    if request.cookies.get(COOKIE):
        try:
            uid = owner(request, db)["student_id"]
        except HTTPException as exc:
            if exc.status_code != 401:
                raise
    topics = {}
    all_ids = set()
    from app.main import read_pilot_graph
    for slug, cfg in PILOTS.items():
        if cfg["discipline"] != discipline["name"]:
            continue
        nodes, _, _ = read_pilot_graph(cfg, db, resources=False)
        ids = [n["competency_id"] for n in nodes]
        goal = next((n["competency_id"] for n in nodes if n["name"] == cfg["goal"]), None)
        topics[slug] = {"title": cfg["topic"], "goal": goal, "skills": ids,
                        "parents": PARENTS.get(slug, []), "orientation": None}
        all_ids.update(ids)
    results = {}
    if uid:
        _, latest = profile_estimates(db, uid, sorted(all_ids))
        results = {skill: r for skill, r in latest.items() if r["total"]}
    goals = {t["goal"]: t for t in topics.values() if t["goal"]}
    policy = orientation_policy()
    summaries = orientation_summaries(db, uid, list(goals), policy)
    for skill, summary in summaries.items():
        goals[skill]["orientation"] = summary
    return {"signed_in": bool(uid), "topics": topics, "results": results, "orientation_policy": policy}


def orientation_policy():
    return {"minimum": max(2, int(os.getenv("REMI_ORIENTATION_MIN_ANSWERS", "3"))),
            "pass_percent": max(1, min(100, int(os.getenv("REMI_ORIENTATION_PASS_PERCENT", "75"))))}


def summarize_orientation(rows, policy, signed_in):
    # The approved view contains only the latest approved version of each distinct question.
    answered = sum(r["outcome"] in ("correct", "review") for r in rows)
    correct = sum(r["outcome"] == "correct" for r in rows)
    pending = next((r for r in rows if r["outcome"] is None), None)
    completed = sum(r["outcome"] is not None for r in rows)
    outcome = None
    if completed:
        outcome = "insufficient"
        if pending is None and answered >= policy["minimum"]:
            outcome = "passed" if 100 * correct >= policy["pass_percent"] * answered else "review"
    return {"total": len(rows), "completed": completed, "answered": answered, "correct": correct,
            "outcome": outcome, "next": {k: pending[k] for k in
            ("question_version_id", "question_text", "options_snapshot")} if signed_in and pending else None}


def orientation_summaries(db, uid, goals, policy):
    grouped = defaultdict(list)
    for row in db.execute("""SELECT q.competency_id,q.question_version_id,q.question_text,q.options_snapshot,
                         a.outcome FROM approved_pilot_questions q LEFT JOIN map_answers a
                         ON a.question_version_id=q.question_version_id AND a.student_id=%s
                         WHERE q.pilot_phase='orientation' AND q.competency_id=ANY(%s)
                         ORDER BY q.question_version_id""", (uid, goals)):
        grouped[row["competency_id"]].append(row)
    return {skill: summarize_orientation(rows, policy, uid is not None) for skill, rows in grouped.items()}


def normalize_orientation(row):
    # Old clients recorded a separate outcome for the same unanswered question.
    if row["outcome"] == "unknown":
        row["outcome"] = "skipped"
    return row


class Reply(BaseModel):
    version: int
    action: Literal["answer","skipped"]
    value: str = Field(default="",max_length=256)


@router.post("/{discipline_id}/{slug}/orientation")
def save_orientation(discipline_id: int, slug: str, data: Reply, person=Depends(owner), db=DB):
    cfg = PILOTS.get(slug)
    if not cfg or slug == "modeling":
        raise HTTPException(404, "Нет вводной проверки.")
    # Serialize review/withdrawal with accepting a response to this version.
    db.execute("""SELECT q.question_id FROM questions q JOIN question_versions v USING(question_id)
                  WHERE v.question_version_id=%s FOR UPDATE OF q""", (data.version,))
    item = db.execute("""SELECT v.* FROM approved_pilot_questions v JOIN competencies c USING(competency_id)
        JOIN topics t USING(topic_id) JOIN disciplines d USING(discipline_id)
        WHERE d.is_active AND d.discipline_id=%s AND d.name=%s AND t.name=%s AND c.name=%s
        AND v.pilot_phase='orientation' AND v.question_version_id=%s""",
        (discipline_id,cfg["discipline"],cfg["topic"],cfg["goal"],data.version)).fetchone()
    if not item:
        raise HTTPException(409, "Вопрос обновлён или снят с проверки. Откройте карту снова.")
    outcome = data.action
    if data.action == "answer":
        if data.value not in item["options_snapshot"]:
            raise HTTPException(422, "Выберите предложенный вариант.")
        outcome = "correct" if data.value == item["expected_answer"] else "review"
    args = (person["student_id"], data.version)
    db.execute("""INSERT INTO map_answers(student_id,question_version_id,outcome) VALUES (%s,%s,%s)
                  ON CONFLICT DO NOTHING""", (*args, outcome))
    result = normalize_orientation(db.execute("SELECT outcome FROM map_answers WHERE student_id=%s AND question_version_id=%s", args).fetchone())
    skill = item["competency_id"]
    result["orientation"] = orientation_summaries(db, person["student_id"], [skill], orientation_policy())[skill]
    return result

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator

from app.accounts import DB, moderator, owner

router = APIRouter(prefix="/api/course-suggestions")


class Suggestion(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    competency_id: int = Field(gt=0, le=2147483647)
    title: str = Field(min_length=1, max_length=200)
    url: HttpUrl

    @field_validator("url")
    @classmethod
    def validate_link(cls, url):
        if url.username or url.password or len(str(url)) > 2048:
            raise ValueError("Укажите ссылку на курс без данных для входа.")
        return url


class Decision(BaseModel):
    status: Literal["approved", "rejected"]


@router.post("", status_code=201)
def submit(data: Suggestion, person=Depends(owner), db=DB):
    row = db.execute("""INSERT INTO course_suggestions(competency_id, submitted_by, title, url)
        SELECT competency_id,%s,%s,%s FROM competencies WHERE competency_id=%s
        RETURNING course_id,status""", (person["student_id"],data.title,str(data.url),data.competency_id)).fetchone()
    if not row:
        raise HTTPException(404, "Тема не найдена.")
    return row


@router.get("/pending", dependencies=[Depends(moderator)])
def pending(db=DB):
    return db.execute("""SELECT s.course_id,s.title,s.url,c.name AS skill,t.name AS topic,d.name AS discipline
        FROM course_suggestions s JOIN competencies c USING(competency_id)
        JOIN topics t USING(topic_id) JOIN disciplines d USING(discipline_id)
        WHERE s.status='pending' ORDER BY s.course_id""").fetchall()


@router.post("/{course_id}/decision")
def decide(course_id: int, data: Decision, mod=Depends(moderator), db=DB):
    row = db.execute("""UPDATE course_suggestions SET status=%s,reviewed_by=%s,reviewed_at=now()
        WHERE course_id=%s AND status='pending' RETURNING course_id,status""", (data.status,mod,course_id)).fetchone()
    if not row:
        raise HTTPException(409, "Предложение уже рассмотрено или отсутствует.")
    return row


def add_approved_courses(db, skill_id, materials):
    rows = db.execute("""SELECT title,url FROM course_suggestions
        WHERE competency_id=%s AND status='approved' ORDER BY course_id""", (skill_id,)).fetchall()
    for row in rows:
        materials["items"].append({**row, "course": "Курс от пользователя", "access": "Внешний курс",
                                   "description": "Одобрен преподавателем для этой темы.",
                                   "reason": "Одобрен преподавателем для этой темы."})
    if rows and materials["mode"] == "empty":
        materials["mode"] = "links"
    return materials

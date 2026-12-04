import hashlib
import hmac
import logging
import os
import re
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, Field

from app.auth_limits import admission
from app.pilot_db import open_database

router = APIRouter(prefix="/api/account")
COOKIE = "remi_session"


def database():
    with open_database() as connection:
        yield connection


DB = Depends(database, scope="function")


def digest(token):
    return hashlib.sha256(token.encode()).digest()


def owner(request: Request, db=DB):
    row = db.execute("""SELECT s.student_id,s.display_name,s.email,m.moderator_id FROM web_tokens t
        JOIN students s USING(student_id) LEFT JOIN moderators m USING(student_id)
        WHERE digest=%s AND expires_at>now()""",(digest(request.cookies.get(COOKIE,"")),)).fetchone()
    if not row:
        raise HTTPException(401,"Войдите в профиль.")
    return row


def moderator(person=Depends(owner)):
    if not person["moderator_id"]:
        raise HTTPException(403,"Нужна роль модератора.")
    return person["moderator_id"]


def password_key(password, salt):
    return hashlib.scrypt(password.encode(),salt=salt,n=2**15,r=8,p=3,maxmem=80*1024**2).hex()


def hash_password(password):
    salt = secrets.token_bytes(16)
    return f"scrypt-v1${salt.hex()}${password_key(password,salt)}"


def password_matches(password, stored):
    parts = (stored or "").split("$")
    known = len(parts)==3 and parts[0]=="scrypt-v1"
    candidate = password_key(password,bytes.fromhex(parts[1]) if known else bytes(16))
    return known and hmac.compare_digest(candidate,parts[2])


class Credentials(BaseModel):
    email: str = Field(min_length=3,max_length=254)
    password: str = Field(min_length=8,max_length=256)


class Registration(Credentials):
    alias: str = Field(min_length=1,max_length=100)


def issue_cookie(db, response, student_id):
    token = secrets.token_urlsafe(32)
    db.execute("INSERT INTO web_tokens VALUES (%s,%s,now()+interval '7 days')",(digest(token),student_id))
    response.set_cookie(COOKIE,token,httponly=True,samesite="strict",max_age=604800,
                        secure=os.getenv("REMI_HTTPS")=="1" or os.getenv("REMI_ENV")=="production")


@router.post("/register")
def register(data: Registration, response: Response, request: Request, db=DB):
    with admission(request.client.host,data.email.strip().lower()):
        return register_profile(data,response,db)


def display_alias(value):
    alias = value.strip()
    if not alias or not value.isprintable():
        raise HTTPException(422, "Введите видимый псевдоним в одну строку.")
    words = re.findall(r"[^\W\d_]+", alias.casefold().replace("ё", "е"))
    if {"блядь", "блять", "хуй", "пизда", "ебать"}.intersection(words):
        raise HTTPException(422, "Выберите другой псевдоним.")
    return alias


def register_profile(data,response,db):
    email = data.email.strip().lower()
    alias = display_alias(data.alias)
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",email):
        raise HTTPException(422,"Укажите псевдоним и адрес почты.")
    stored = hash_password(data.password)
    row = db.execute("""INSERT INTO students(display_name,email,password_hash) VALUES (%s,%s,%s)
                        ON CONFLICT(email) DO NOTHING RETURNING student_id""",(alias,email,stored)).fetchone()
    if not row:
        raise HTTPException(409,"Этот адрес уже используется.")
    issue_cookie(db,response,row["student_id"])
    return {"alias": alias}


@router.post("/login")
def login(data: Credentials, response: Response, request: Request, db=DB):
    with admission(request.client.host,data.email.strip().lower()):
        return authenticate(data,response,db)


def authenticate(data,response,db):
    row = db.execute("SELECT student_id,password_hash FROM students WHERE email=%s",
                     (data.email.strip().lower(),)).fetchone()
    if not password_matches(data.password,row["password_hash"] if row else None):
        raise HTTPException(401,"Проверьте почту и пароль.")
    issue_cookie(db,response,row["student_id"])
    return {"ok": True}


@router.get("/me")
def me(person=Depends(owner)):
    return {"alias":person["display_name"],"email":person["email"],"moderator":bool(person["moderator_id"])}


@router.post("/logout")
def logout(request: Request,response: Response,db=DB):
    db.execute("DELETE FROM web_tokens WHERE digest=%s",(digest(request.cookies.get(COOKIE,"")),))
    response.delete_cookie(COOKIE)
    return {"ok": True}


class RecoveryRequest(BaseModel):
    email: str = Field(min_length=3,max_length=254)


class RecoveryFinish(BaseModel):
    token: str = Field(min_length=30,max_length=128)
    password: str = Field(min_length=8,max_length=256)


def send_recovery(address, token):
    send_code(address, token, "Восстановление пароля REMI AI")


def send_code(address, token, subject):
    import smtplib
    import ssl
    from email.message import EmailMessage
    host = os.getenv("REMI_SMTP_HOST")
    sender = os.getenv("REMI_SMTP_FROM")
    if not host or not sender:
        raise HTTPException(503,"Доставка писем пока не настроена. Обратитесь к организатору обучения.")
    letter = EmailMessage()
    letter["To"],letter["From"],letter["Subject"] = address,sender,subject
    letter.set_content(f"Введите одноразовый код на странице «Моё обучение» в течение 15 минут.\n\n{token}")
    try:
        with smtplib.SMTP_SSL(host,int(os.getenv("REMI_SMTP_PORT","465")),timeout=6,context=ssl.create_default_context()) as smtp:
            if os.getenv("REMI_SMTP_USER"):
                smtp.login(os.environ["REMI_SMTP_USER"],os.environ["REMI_SMTP_PASSWORD"])
            smtp.send_message(letter)
    except (OSError, smtplib.SMTPException, KeyError, ValueError, OverflowError) as exc:
        # SMTP replies may contain recipient addresses. Record only the failure type.
        logging.getLogger("remi").warning("SMTP delivery failed (%s)", type(exc).__name__)
        raise HTTPException(503,"Письмо сейчас доставить не удалось. Попробуйте позже.") from None


@router.post("/recovery")
def recover(data:RecoveryRequest,request:Request,db=DB):
    email = data.email.strip().lower()
    with admission(request.client.host,email):
        if not os.getenv("REMI_SMTP_HOST") or not os.getenv("REMI_SMTP_FROM"):
            raise HTTPException(503,"Доставка писем пока не настроена. Обратитесь к организатору обучения.")
        row = db.execute("SELECT student_id FROM students WHERE email=%s AND password_hash IS NOT NULL FOR UPDATE",(email,)).fetchone()
        if row:
            token = secrets.token_urlsafe(32)
            db.execute("DELETE FROM profile_recovery WHERE student_id=%s OR expires_at<=now()",(row["student_id"],))
            db.execute("INSERT INTO profile_recovery VALUES (%s,%s,now()+interval '15 minutes')",(digest(token),row["student_id"]))
            send_recovery(email,token)
    return {"message":"Если профиль зарегистрирован, код придёт на его почту."}


@router.post("/recovery/finish")
def finish_recovery(data:RecoveryFinish,request:Request,db=DB):
    with admission(request.client.host,digest(data.token).hex()):
        owner_row = db.execute("SELECT student_id FROM profile_recovery WHERE digest=%s", (digest(data.token),)).fetchone()
        if owner_row:
            lock_profile(db, owner_row["student_id"])
        row = db.execute("DELETE FROM profile_recovery WHERE digest=%s AND expires_at>now() RETURNING student_id",
                         (digest(data.token),)).fetchone()
        if not row:
            raise HTTPException(400,"Код недействителен или истёк.")
        stored = hash_password(data.password)
        db.execute("UPDATE students SET password_hash=%s WHERE student_id=%s",(stored,row["student_id"]))
        db.execute("DELETE FROM profile_email_changes WHERE student_id=%s",(row["student_id"],))
        db.execute("DELETE FROM web_tokens WHERE student_id=%s",(row["student_id"],))
    return {"message":"Пароль обновлён. Войдите с новым паролем."}


class ChangePassword(BaseModel):
    old_password: str = Field(min_length=1, max_length=256)
    password: str = Field(min_length=8, max_length=256)


class ChangeEmail(RecoveryRequest):
    old_password: str = Field(min_length=1, max_length=256)


class ConfirmEmail(BaseModel):
    token: str = Field(min_length=30, max_length=128)


def lock_profile(db, uid):
    return db.execute("SELECT email,password_hash FROM students WHERE student_id=%s FOR UPDATE",
                      (uid,)).fetchone()


def verify_current_password(profile, password):
    if not profile or not password_matches(password, profile["password_hash"]):
        raise HTTPException(400, "Текущий пароль введён неверно.")


@router.post("/password")
def change_password(data: ChangePassword, request: Request, response: Response, person=Depends(owner), db=DB):
    uid = person["student_id"]
    with admission(request.client.host, person["email"]):
        verify_current_password(lock_profile(db, uid), data.old_password)
        db.execute("UPDATE students SET password_hash=%s WHERE student_id=%s", (hash_password(data.password), uid))
        db.execute("DELETE FROM profile_recovery WHERE student_id=%s", (uid,))
        db.execute("DELETE FROM profile_email_changes WHERE student_id=%s", (uid,))
        db.execute("DELETE FROM web_tokens WHERE student_id=%s", (uid,))
        issue_cookie(db, response, uid)
    return {"message": "Пароль изменён. Другие сеансы завершены."}


@router.post("/email")
def request_email_change(data: ChangeEmail, request: Request, person=Depends(owner), db=DB):
    uid = person["student_id"]
    address = data.email.strip().lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", address):
        raise HTTPException(422, "Проверьте адрес почты.")
    with admission(request.client.host, person["email"]):
        profile = lock_profile(db, uid)
        verify_current_password(profile, data.old_password)
        if profile["email"] == address or db.execute("SELECT 1 FROM students WHERE email=%s", (address,)).fetchone():
            raise HTTPException(409, "Этот адрес уже используется.")
        token = secrets.token_urlsafe(32)
        db.execute("DELETE FROM profile_email_changes WHERE student_id=%s", (uid,))
        db.execute("""INSERT INTO profile_email_changes(student_id,new_email,digest,expires_at)
                      VALUES (%s,%s,%s,now()+interval '15 minutes')""", (uid,address,digest(token)))
        send_code(address, token, "Подтверждение новой почты REMI AI")
    return {"message": "Код отправлен на новую почту. Введите его в течение 15 минут."}


@router.post("/email/confirm")
def confirm_email(data: ConfirmEmail, request: Request, person=Depends(owner), db=DB):
    uid = person["student_id"]
    with admission(request.client.host, person["email"]):
        lock_profile(db, uid)
        pending = db.execute("""DELETE FROM profile_email_changes
            WHERE student_id=%s AND digest=%s AND expires_at>clock_timestamp() RETURNING new_email""",
            (uid,digest(data.token))).fetchone()
        if not pending:
            raise HTTPException(400, "Код недействителен или истёк.")
        address = pending["new_email"]
        try:
            db.execute("UPDATE students SET email=%s WHERE student_id=%s", (address,uid))
            db.execute("UPDATE moderators SET email=%s WHERE student_id=%s", (address,uid))
        except UniqueViolation:
            raise HTTPException(409, "Этот адрес уже используется.") from None
        db.execute("DELETE FROM profile_recovery WHERE student_id=%s", (uid,))
    return {"email": address, "message": "Новая почта подтверждена."}


@router.get("/routes")
def routes(person=Depends(owner),db=DB):
    from app.catalog_routes import PILOTS
    rows = db.execute("""SELECT pilot_slug,max(started_at) AS last_seen, count(*) AS sessions,
        bool_or(status='in_progress') AS active FROM diagnostic_sessions
        WHERE student_id=%s AND pilot_slug IS NOT NULL GROUP BY pilot_slug ORDER BY last_seen DESC""",(person["student_id"],))
    return [{"slug": r["pilot_slug"], "title": PILOTS[r["pilot_slug"]]["topic"],
             "discipline": PILOTS[r["pilot_slug"]]["discipline"], "last_seen": r["last_seen"],
             "sessions": r["sessions"], "active": r["active"]} for r in rows if r["pilot_slug"] in PILOTS]


@router.get("/orientation")
def orientation_history(person=Depends(owner),db=DB):
    return db.execute("""SELECT d.discipline_id, d.name, count(DISTINCT t.topic_id) AS topics
        FROM map_answers a JOIN approved_pilot_questions v USING(question_version_id)
        JOIN competencies c ON c.competency_id=v.competency_id
        JOIN topics t ON t.topic_id=c.topic_id JOIN disciplines d ON d.discipline_id=t.discipline_id
        WHERE a.student_id=%s AND d.is_active AND v.pilot_phase='orientation'
        GROUP BY d.discipline_id,d.name ORDER BY d.discipline_id""",(person["student_id"],)).fetchall()


@router.get("/support")
def support():
    return {"email":os.getenv("REMI_SUPPORT_EMAIL") or "remi.ai@internet.ru",
            "data_notice":os.getenv("REMI_DATA_NOTICE") or None}

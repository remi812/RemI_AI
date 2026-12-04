"""Подготовить отдельную синтетическую базу и запустить локальное демо RemI AI."""

import argparse
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import psycopg
from psycopg import sql
from psycopg.errors import DuplicateDatabase

from app import moderation, pilot_admin
from app.accounts import hash_password
from app.adaptive import KEY_SKILLS, graph
from app.availability import fingerprint
from app.pilot_db import open_database
from run_local import main as serve

MIGRATIONS = (1, 3, 5, 6, 7, 8, 9, 17, 18, 19, 20, 21, 22, 23, 24)
SCHEMA_MARKER = "RemI AI synthetic demo (setup_demo)"
REVIEW_NOTE = "Учебный допуск на синтетическом стенде. Предметная экспертиза не проводилась."
MODERATOR_EMAIL = "setup-moderator@example.invalid"


def load_config(path):
    keys = {
        "PGHOST", "PGPORT", "PGUSER", "PGDATABASE", "PGMAINTENANCE_DB", "PGPASSWORD",
        "REMI_HTTP_PORT", "REMI_DEMO_EMAIL", "REMI_DEMO_PASSWORD",
    }
    config = {}
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, separator, value = line.partition("=")
        key = key.strip()
        if not separator or key not in keys or key in config:
            raise ValueError(f"Строка {number} файла {path.name}: проверьте настройки по .env.example.")
        config[key] = value.strip()
    missing = sorted(key for key in keys - {"PGPASSWORD"} if not config.get(key))
    if missing:
        raise ValueError(f"Заполните настройки по .env.example: {', '.join(missing)}.")
    database = config["PGDATABASE"]
    if len(database) > 63 or not re.fullmatch(r"[a-z_][a-z0-9_]*_demo", database):
        raise ValueError("Укажите отдельную базу с именем в нижнем регистре и суффиксом _demo.")
    if database == config["PGMAINTENANCE_DB"]:
        raise ValueError("Служебная база и демобаза должны различаться.")
    for key in ("PGPORT", "REMI_HTTP_PORT"):
        if not re.fullmatch(r"[0-9]{1,5}", config[key]) or not 1 <= int(config[key]) <= 65535:
            raise ValueError(f"{key} должен быть целым числом от 1 до 65535.")
    email = config["REMI_DEMO_EMAIL"].lower()
    if (len(email) > 254 or not re.fullmatch(r"[^\s@]+@example\.invalid", email)
            or email == MODERATOR_EMAIL):
        raise ValueError("Укажите вымышленный адрес студента на example.invalid.")
    if not 8 <= len(config["REMI_DEMO_PASSWORD"]) <= 256:
        raise ValueError("Укажите пароль студента длиной от 8 до 256 символов.")
    config["REMI_DEMO_EMAIL"] = email
    return config


def create_database(config):
    name = config["PGDATABASE"]
    with psycopg.connect(host=config["PGHOST"], port=config["PGPORT"], user=config["PGUSER"],
                         dbname=config["PGMAINTENANCE_DB"], connect_timeout=3, autocommit=True) as db:
        if not db.execute("SELECT 1 FROM pg_database WHERE datname=%s", (name,)).fetchone():
            try:
                statement = sql.SQL("CREATE DATABASE {} TEMPLATE template0 ENCODING 'UTF8'")
                db.execute(statement.format(sql.Identifier(name)))
            except DuplicateDatabase:
                pass  # Другой запуск успел создать ту же базу.


def initialize_schema(db):
    schema = db.execute("""SELECT obj_description(oid, 'pg_namespace') AS marker
        FROM pg_namespace WHERE nspname='remi_project'""").fetchone()
    if schema:
        if schema["marker"] != SCHEMA_MARKER:
            raise ValueError("В базе уже есть другая установка RemI AI. Выберите новое имя демобазы.")
        return
    if db.execute("""SELECT 1 FROM pg_namespace WHERE nspname NOT IN
        ('public', 'information_schema') AND nspname !~ '^pg_'
        UNION ALL SELECT 1 FROM pg_depend
        WHERE refclassid='pg_namespace'::regclass AND refobjid='public'::regnamespace LIMIT 1""").fetchone():
        raise ValueError("В базе уже есть пользовательские объекты. Выберите новое имя демобазы.")

    # Миграции обычно управляют собственными транзакциями. Здесь весь набор
    # применяется атомарно вместе с каталогом и демоданными.
    for version in MIGRATIONS:
        path, = pilot_admin.DATABASE.glob(f"{version:02}_*.sql")
        lines = path.read_text(encoding="utf-8-sig").rstrip().splitlines()
        start = next(i for i, line in enumerate(lines) if line.strip() and not line.lstrip().startswith("--"))
        if lines[start].strip() != "BEGIN;" or lines[-1].strip() != "COMMIT;":
            raise ValueError(f"Проверьте границы транзакции в миграции {path.name}.")
        db.execute("\n".join(lines[start + 1:-1]))
    db.execute(sql.SQL("COMMENT ON SCHEMA remi_project IS {}").format(sql.Literal(SCHEMA_MARKER)))


def load_catalog(db):
    catalog = pilot_admin.DATABASE / "course_catalog.json"
    for item in json.loads(catalog.read_text(encoding="utf-8")):
        db.execute("""UPDATE catalog_resources c SET checked_on=%(checked_on)s,
            link_status=%(link_status)s, link_note=%(link_note)s FROM learning_resources r
            WHERE c.resource_id=r.resource_id AND r.url=%(url)s
            AND (c.checked_on IS NULL OR c.checked_on < %(checked_on)s::date)""", item)
    pilot_admin.seed(db, pilot_admin.SECTIONS)
    db.execute("INSERT INTO release_catalog(version) VALUES (20),(21) ON CONFLICT DO NOTHING")


def approve_demo_content(db):
    operator = db.execute("SELECT moderator_id FROM moderators WHERE email=%s", (MODERATOR_EMAIL,)).fetchone()
    if not operator:
        operator = db.execute("""INSERT INTO moderators(display_name,email) VALUES (%s,%s)
            RETURNING moderator_id""", ("Учебный модератор", MODERATOR_EMAIL)).fetchone()
    moderator_id = operator["moderator_id"]
    content_decision = moderation.Review(decision="approved", note=REVIEW_NOTE)
    for kind, entries in moderation.inventory(db=db).items():
        for item in entries:
            if item["status"] == "pending":
                moderation.review(kind, item["id"], content_decision, mod=moderator_id, db=db)
    for slug, keys in KEY_SKILLS.items():
        _, nodes, edges = graph(slug, db)
        signature = fingerprint(slug, nodes, edges, keys)
        if not db.execute("SELECT 1 FROM graph_reviews WHERE slug=%s AND fingerprint=%s",
                          (slug, signature)).fetchone():
            graph_decision = moderation.GraphReview(fingerprint=signature, approved=True, note=REVIEW_NOTE)
            moderation.decide_graph(slug, graph_decision, mod=moderator_id, db=db)


def setup(config):
    for key in ("PGHOST", "PGPORT", "PGUSER", "PGDATABASE", "REMI_HTTP_PORT"):
        os.environ[key] = config[key]
    os.environ["REMI_ENV"] = "demo"
    os.environ["REMI_HTTPS"] = "0"
    if config.get("PGPASSWORD"):
        os.environ["PGPASSWORD"] = config["PGPASSWORD"]
    create_database(config)
    with open_database() as db:
        db.execute("SELECT pg_advisory_xact_lock(73642,18)")
        initialize_schema(db)
        load_catalog(db)
        approve_demo_content(db)
        email = config["REMI_DEMO_EMAIL"]
        if not db.execute("SELECT 1 FROM students WHERE email=%s", (email,)).fetchone():
            db.execute("INSERT INTO students(display_name,email,password_hash) VALUES (%s,%s,%s)",
                       ("Демо-студент", email, hash_password(config["REMI_DEMO_PASSWORD"])))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env", help="файл настроек по образцу .env.example")
    parser.add_argument("--setup-only", action="store_true", help="подготовить базу без запуска сайта")
    args = parser.parse_args()
    try:
        if not args.env_file.is_file():
            raise ValueError("Скопируйте .env.example в .env и заполните параметры PostgreSQL.")
        config = load_config(args.env_file)
        setup(config)
    except (OSError, ValueError, psycopg.Error) as error:
        parser.exit(1, f"Ошибка подготовки демо: {error}\n")
    print(f"Демобаза {config['PGDATABASE']} готова. Вход: {config['REMI_DEMO_EMAIL']}", flush=True)
    if not args.setup_only:
        sys.argv = [sys.argv[0], "--test"]
        serve()


if __name__ == "__main__":
    main()

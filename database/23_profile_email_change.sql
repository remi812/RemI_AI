BEGIN;
SET LOCAL search_path=remi_project,pg_catalog;
CREATE TABLE profile_email_changes (
    student_id integer PRIMARY KEY REFERENCES students ON DELETE CASCADE,
    new_email varchar(254) NOT NULL,
    digest bytea NOT NULL,
    expires_at timestamptz NOT NULL
);
INSERT INTO catalog_migrations(version) VALUES (23);
COMMIT;

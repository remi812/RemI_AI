BEGIN;
SET LOCAL search_path=remi_project,pg_catalog;
CREATE TABLE course_suggestions (
    course_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    competency_id integer NOT NULL REFERENCES competencies,
    submitted_by integer REFERENCES students ON DELETE SET NULL,
    title varchar(200) NOT NULL CHECK (btrim(title) <> ''),
    url varchar(2048) NOT NULL CHECK (url ~ '^https?://'),
    status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','approved','rejected')),
    submitted_at timestamptz NOT NULL DEFAULT now(),
    reviewed_by integer REFERENCES moderators,
    reviewed_at timestamptz,
    CHECK ((status = 'pending' AND reviewed_by IS NULL AND reviewed_at IS NULL)
        OR (status <> 'pending' AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)),
    -- Reserved aggregates for future voting. The web role cannot write them.
    vote_count integer NOT NULL DEFAULT 0 CHECK (vote_count >= 0),
    rating_sum integer NOT NULL DEFAULT 0
);
CREATE INDEX course_suggestions_topic ON course_suggestions(competency_id,course_id) WHERE status = 'approved';
CREATE INDEX course_suggestions_pending ON course_suggestions(course_id) WHERE status = 'pending';
INSERT INTO catalog_migrations(version) VALUES (24);
COMMIT;

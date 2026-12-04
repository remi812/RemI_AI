BEGIN;
SET LOCAL search_path TO remi_project;
ALTER TABLE questions DROP CONSTRAINT questions_pilot_phase_check;
ALTER TABLE questions ADD CONSTRAINT questions_pilot_phase_check
 CHECK (pilot_phase IN ('initial','retake','orientation'));
CREATE TABLE map_answers (
 student_id integer NOT NULL REFERENCES students ON DELETE CASCADE,
 question_version_id integer NOT NULL REFERENCES question_versions,
 outcome text NOT NULL CHECK(outcome IN ('correct','review','unknown','skipped')),
 PRIMARY KEY(student_id,question_version_id)
);
INSERT INTO catalog_migrations(version) VALUES(21);
COMMIT;

-- psql -v runtime_role=remi_web -f ops/runtime-role.sql
-- Operator provisions a LOGIN role without superuser, CREATEDB, CREATEROLE or schema ownership.
\set ON_ERROR_STOP on
BEGIN;
GRANT USAGE ON SCHEMA remi_project TO :"runtime_role";
SET LOCAL search_path=remi_project,pg_catalog;
GRANT SELECT ON disciplines,topics,competencies,prerequisites,catalog_resources,
  learning_resources,competency_resources,course_sections,approved_pilot_questions,questions,
  question_versions,question_reviews,resource_reviews,moderators,students,diagnostic_sessions,
  student_answers,mastery_estimates,estimate_evidence,pilot_issues,web_tokens,profile_recovery,
  graph_reviews,catalog_migrations,release_catalog TO :"runtime_role";
GRANT INSERT ON students,diagnostic_sessions,pilot_issues,student_answers,mastery_estimates,
  estimate_evidence,web_tokens,profile_recovery,graph_reviews,question_reviews,resource_reviews TO :"runtime_role";
GRANT SELECT, INSERT ON map_answers TO :"runtime_role";
GRANT SELECT, INSERT, DELETE ON profile_email_changes TO :"runtime_role";
GRANT UPDATE(email) ON moderators TO :"runtime_role";
GRANT SELECT ON course_suggestions TO :"runtime_role";
GRANT INSERT(competency_id,submitted_by,title,url),UPDATE(status,reviewed_by,reviewed_at)
  ON course_suggestions TO :"runtime_role";
GRANT UPDATE(password_hash,email) ON students TO :"runtime_role";
GRANT UPDATE(status,finished_at,stop_reason) ON diagnostic_sessions TO :"runtime_role";
GRANT UPDATE(answer_id,withdrawn) ON pilot_issues TO :"runtime_role";
GRANT UPDATE(validation_status) ON questions TO :"runtime_role";
GRANT UPDATE(review_status) ON learning_resources TO :"runtime_role";
GRANT UPDATE(vector,encoder) ON course_sections TO :"runtime_role";
GRANT DELETE ON profile_recovery,web_tokens TO :"runtime_role";
-- This role is dedicated to RemI. Reconcile grants from the initial release.
REVOKE USAGE ON ALL SEQUENCES IN SCHEMA remi_project FROM :"runtime_role";
GRANT USAGE ON SEQUENCE course_suggestions_course_id_seq,students_student_id_seq,diagnostic_sessions_session_id_seq,
  student_answers_answer_id_seq,mastery_estimates_estimate_id_seq,
  graph_reviews_review_id_seq,question_reviews_review_id_seq,resource_reviews_review_id_seq
  TO :"runtime_role";
COMMIT;

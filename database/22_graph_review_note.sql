BEGIN;
SET LOCAL search_path=remi_project,pg_catalog;
ALTER TABLE graph_reviews ADD COLUMN IF NOT EXISTS note text NOT NULL DEFAULT '';
INSERT INTO catalog_migrations(version) VALUES(22) ON CONFLICT DO NOTHING;
COMMIT;

USE healthy360_db;

ALTER TABLE educational_articles
  ADD COLUMN author_name VARCHAR(120) NOT NULL DEFAULT 'Dr. Tan Wei Ming' AFTER author_id,
  ADD COLUMN author_credentials VARCHAR(200) NOT NULL DEFAULT 'MSc Sports & Exercise Science' AFTER author_name,
  ADD COLUMN read_time_minutes INT NOT NULL DEFAULT 6 AFTER content_body,
  ADD COLUMN references_json JSON NULL AFTER read_time_minutes;

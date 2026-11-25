USE healthy360_db;

ALTER TABLE users
  ADD COLUMN account_status ENUM('active', 'suspended', 'deactivated') NOT NULL DEFAULT 'active' AFTER is_active,
  ADD COLUMN business_profile_json JSON NULL AFTER account_status;

UPDATE users
  SET account_status = 'suspended'
  WHERE is_active = 0 AND id > 0;

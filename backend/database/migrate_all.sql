USE healthy360_db;

DROP PROCEDURE IF EXISTS healthy360_safe_migrate;
DELIMITER $$
CREATE PROCEDURE healthy360_safe_migrate()
BEGIN
    -- 1. users columns
    IF NOT EXISTS (SELECT 1 FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA='healthy360_db' AND TABLE_NAME='users' AND COLUMN_NAME='account_status') THEN
        ALTER TABLE users ADD COLUMN account_status ENUM('active','suspended','deactivated') NOT NULL DEFAULT 'active' AFTER is_active;
        UPDATE users SET account_status = 'suspended' WHERE is_active = 0 AND id > 0;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA='healthy360_db' AND TABLE_NAME='users' AND COLUMN_NAME='business_profile_json') THEN
        ALTER TABLE users ADD COLUMN business_profile_json JSON NULL AFTER account_status;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA='healthy360_db' AND TABLE_NAME='users' AND COLUMN_NAME='points_balance') THEN
        ALTER TABLE users ADD COLUMN points_balance INT NOT NULL DEFAULT 0 AFTER business_profile_json;
    END IF;

    -- 2. educational_articles columns
    IF NOT EXISTS (SELECT 1 FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA='healthy360_db' AND TABLE_NAME='educational_articles' AND COLUMN_NAME='author_name') THEN
        ALTER TABLE educational_articles ADD COLUMN author_name VARCHAR(120) NOT NULL DEFAULT 'Dr. Tan Wei Ming' AFTER author_id;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA='healthy360_db' AND TABLE_NAME='educational_articles' AND COLUMN_NAME='author_credentials') THEN
        ALTER TABLE educational_articles ADD COLUMN author_credentials VARCHAR(200) NOT NULL DEFAULT 'MSc Sports & Exercise Science' AFTER author_name;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA='healthy360_db' AND TABLE_NAME='educational_articles' AND COLUMN_NAME='read_time_minutes') THEN
        ALTER TABLE educational_articles ADD COLUMN read_time_minutes INT NOT NULL DEFAULT 6 AFTER content_body;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA='healthy360_db' AND TABLE_NAME='educational_articles' AND COLUMN_NAME='references_json') THEN
        ALTER TABLE educational_articles ADD COLUMN references_json JSON NULL AFTER read_time_minutes;
    END IF;

    -- 3. products columns & enum
    ALTER TABLE products
      MODIFY COLUMN product_type ENUM('meal_plan','workout_plan','article','subscription','partner_perk','partner_program') NOT NULL;

    IF NOT EXISTS (SELECT 1 FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA='healthy360_db' AND TABLE_NAME='products' AND COLUMN_NAME='business_user_id') THEN
        ALTER TABLE products ADD COLUMN business_user_id INT NULL AFTER product_type;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA='healthy360_db' AND TABLE_NAME='products' AND COLUMN_NAME='sponsor_name') THEN
        ALTER TABLE products ADD COLUMN sponsor_name VARCHAR(150) NULL AFTER business_user_id;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA='healthy360_db' AND TABLE_NAME='products' AND COLUMN_NAME='is_sponsored') THEN
        ALTER TABLE products ADD COLUMN is_sponsored BOOLEAN NOT NULL DEFAULT FALSE AFTER sponsor_name;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA='healthy360_db' AND TABLE_NAME='products' AND COLUMN_NAME='points_cost') THEN
        ALTER TABLE products ADD COLUMN points_cost INT NOT NULL DEFAULT 0 AFTER price_cents;
    END IF;
END$$
DELIMITER ;

CALL healthy360_safe_migrate();
DROP PROCEDURE IF EXISTS healthy360_safe_migrate;

CREATE TABLE IF NOT EXISTS point_transactions (
    tx_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    amount INT NOT NULL,
    source_type VARCHAR(40) NOT NULL,
    reference_key VARCHAR(120) NULL,
    description VARCHAR(255) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_points_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    INDEX idx_points_user (user_id)
) ENGINE=InnoDB;

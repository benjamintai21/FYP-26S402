USE healthy360_db;

ALTER TABLE users
  ADD COLUMN points_balance INT NOT NULL DEFAULT 0 AFTER business_profile_json;

ALTER TABLE products
  ADD COLUMN points_cost INT NOT NULL DEFAULT 0 AFTER price_cents;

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

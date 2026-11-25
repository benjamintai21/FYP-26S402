USE healthy360_db;

ALTER TABLE products
  MODIFY COLUMN product_type ENUM('meal_plan', 'workout_plan', 'article', 'subscription', 'partner_perk', 'partner_program') NOT NULL,
  ADD COLUMN business_user_id INT NULL AFTER product_type,
  ADD COLUMN sponsor_name VARCHAR(150) NULL AFTER business_user_id,
  ADD COLUMN is_sponsored BOOLEAN NOT NULL DEFAULT FALSE AFTER sponsor_name;

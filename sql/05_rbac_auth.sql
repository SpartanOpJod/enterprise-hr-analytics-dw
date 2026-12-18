-- 05_rbac_auth.sql
-- Lightweight RBAC authentication & role tables in hr_oltp.
-- Application startup (AuthManager.ensure_rbac_tables) also creates/seeds these idempotently.

USE hr_oltp;

CREATE TABLE IF NOT EXISTS roles (
    role_id INT AUTO_INCREMENT PRIMARY KEY,
    role_name VARCHAR(40) NOT NULL UNIQUE,
    description VARCHAR(255) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS app_users (
    user_id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(50) NOT NULL UNIQUE,
    display_name VARCHAR(100) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role_id INT NOT NULL,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_login_at DATETIME NULL,
    CONSTRAINT fk_app_users_role
        FOREIGN KEY (role_id) REFERENCES roles(role_id)
        ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT IGNORE INTO roles (role_name, description) VALUES
    ('Admin / HR Lead', 'Full access to analytics, employee profile updates, onboarding, projects, reviews, and DB settings'),
    ('HR Operations', 'Access to analytics, employee onboarding, project assignments, and performance reviews'),
    ('Viewer / Analyst', 'Read-only access to the executive HR analytics dashboard');

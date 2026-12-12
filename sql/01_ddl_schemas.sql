-- 01_ddl_schemas.sql
-- Sets up the 3 schemas: hr_staging (raw bulk data), hr_oltp (3NF app DB), and hr_dw (Star Schema).
-- Run this first in MySQL Workbench (or let data/synthesizer.py run it automatically).

CREATE DATABASE IF NOT EXISTS hr_staging;
CREATE DATABASE IF NOT EXISTS hr_oltp;
CREATE DATABASE IF NOT EXISTS hr_dw;

-- 1. Staging area: holds the 100k+ synthesized rows before ETL splits them into OLTP and OLAP
USE hr_staging;

DROP TABLE IF EXISTS stg_hr_events;
CREATE TABLE stg_hr_events (
    stg_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    emp_code VARCHAR(20) NOT NULL,
    first_name VARCHAR(50) NOT NULL,
    last_name VARCHAR(50) NOT NULL,
    email VARCHAR(120) NOT NULL,
    gender VARCHAR(15) NOT NULL,
    age INT NOT NULL,
    education_field VARCHAR(50) NOT NULL,
    hire_date DATE NOT NULL,
    department_name VARCHAR(80) NOT NULL,
    job_role VARCHAR(80) NOT NULL,
    job_level INT NOT NULL,
    monthly_income DECIMAL(12, 2) NOT NULL,
    overtime VARCHAR(5) NOT NULL,
    attrition_flag TINYINT(1) NOT NULL DEFAULT 0,
    project_code VARCHAR(20) NOT NULL,
    project_name VARCHAR(120) NOT NULL,
    project_status VARCHAR(30) NOT NULL,
    allocation_pct INT NOT NULL,
    review_date DATE NULL,
    performance_score DECIMAL(4, 2) NULL,
    job_satisfaction INT NULL,
    work_life_balance INT NULL,
    effective_date DATE NOT NULL,
    event_type VARCHAR(30) NOT NULL,
    INDEX idx_stg_emp_eff (emp_code, effective_date, stg_id),
    INDEX idx_stg_event_type (event_type),
    INDEX idx_stg_proj (project_code)
) ENGINE=InnoDB;

-- 2. OLTP schema (3NF normalized): stores only current operational data used by the app forms
USE hr_oltp;

DROP TABLE IF EXISTS performance_reviews;
DROP TABLE IF EXISTS assignments;
DROP TABLE IF EXISTS projects;
DROP TABLE IF EXISTS employees;
DROP TABLE IF EXISTS departments;

CREATE TABLE departments (
    department_id INT AUTO_INCREMENT PRIMARY KEY,
    department_name VARCHAR(80) NOT NULL UNIQUE,
    location VARCHAR(80) NOT NULL,
    budget DECIMAL(14, 2) NOT NULL DEFAULT 500000.00,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE employees (
    employee_id INT AUTO_INCREMENT PRIMARY KEY,
    emp_code VARCHAR(20) NOT NULL UNIQUE,
    first_name VARCHAR(50) NOT NULL,
    last_name VARCHAR(50) NOT NULL,
    email VARCHAR(120) NOT NULL UNIQUE,
    gender VARCHAR(15) NOT NULL,
    age INT NOT NULL,
    education_field VARCHAR(50) NOT NULL,
    hire_date DATE NOT NULL,
    department_id INT NOT NULL,
    job_role VARCHAR(80) NOT NULL,
    job_level INT NOT NULL DEFAULT 1,
    monthly_income DECIMAL(12, 2) NOT NULL,
    overtime VARCHAR(5) NOT NULL DEFAULT 'No',
    attrition_flag TINYINT(1) NOT NULL DEFAULT 0,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_emp_dept FOREIGN KEY (department_id)
        REFERENCES departments(department_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    INDEX idx_emp_dept (department_id),
    INDEX idx_emp_attrition (attrition_flag)
) ENGINE=InnoDB;

CREATE TABLE projects (
    project_id INT AUTO_INCREMENT PRIMARY KEY,
    project_code VARCHAR(20) NOT NULL UNIQUE,
    project_name VARCHAR(120) NOT NULL,
    department_id INT NOT NULL,
    start_date DATE NOT NULL,
    end_date DATE NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'Active',
    CONSTRAINT fk_proj_dept FOREIGN KEY (department_id)
        REFERENCES departments(department_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    INDEX idx_proj_dept (department_id),
    INDEX idx_proj_status (status)
) ENGINE=InnoDB;

CREATE TABLE assignments (
    assignment_id INT AUTO_INCREMENT PRIMARY KEY,
    employee_id INT NOT NULL,
    project_id INT NOT NULL,
    role_on_project VARCHAR(80) NOT NULL DEFAULT 'Contributor',
    allocation_pct INT NOT NULL DEFAULT 50,
    assigned_date DATE NOT NULL,
    CONSTRAINT fk_assign_emp FOREIGN KEY (employee_id)
        REFERENCES employees(employee_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT fk_assign_proj FOREIGN KEY (project_id)
        REFERENCES projects(project_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    UNIQUE KEY uq_emp_project (employee_id, project_id),
    INDEX idx_assign_proj (project_id)
) ENGINE=InnoDB;

CREATE TABLE performance_reviews (
    review_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    employee_id INT NOT NULL,
    project_id INT NOT NULL,
    review_date DATE NOT NULL,
    performance_score DECIMAL(4, 2) NOT NULL,
    job_satisfaction INT NOT NULL,
    work_life_balance INT NOT NULL,
    reviewer_notes VARCHAR(255) NULL,
    -- Tracks which OLTP reviews still need to be pushed into hr_dw.Fact_PerformanceReviews
    is_synced_to_dw TINYINT(1) NOT NULL DEFAULT 0,
    CONSTRAINT fk_rev_emp FOREIGN KEY (employee_id)
        REFERENCES employees(employee_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT fk_rev_proj FOREIGN KEY (project_id)
        REFERENCES projects(project_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    INDEX idx_rev_emp_date (employee_id, review_date),
    INDEX idx_rev_sync (is_synced_to_dw)
) ENGINE=InnoDB;
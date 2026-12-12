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
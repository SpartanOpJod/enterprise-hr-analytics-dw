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

-- 3. OLAP Data Warehouse (Star Schema): optimized for fast analytics + historical SCD Type 2
USE hr_dw;

DROP TABLE IF EXISTS Fact_PerformanceReviews;
DROP TABLE IF EXISTS Dim_Employee;
DROP TABLE IF EXISTS Dim_Project;
DROP TABLE IF EXISTS Dim_Date;
DROP TABLE IF EXISTS Dim_Department;

CREATE TABLE Dim_Department (
    dept_sk INT AUTO_INCREMENT PRIMARY KEY,
    dept_nk INT NOT NULL UNIQUE,
    department_name VARCHAR(80) NOT NULL UNIQUE,
    location VARCHAR(80) NOT NULL,
    budget DECIMAL(14, 2) NOT NULL
) ENGINE=InnoDB;

CREATE TABLE Dim_Project (
    project_sk INT AUTO_INCREMENT PRIMARY KEY,
    project_nk INT NOT NULL UNIQUE,
    project_code VARCHAR(20) NOT NULL UNIQUE,
    project_name VARCHAR(120) NOT NULL,
    status VARCHAR(30) NOT NULL,
    start_date DATE NOT NULL,
    end_date DATE NULL,
    INDEX idx_dim_proj_status (status)
) ENGINE=InnoDB;

CREATE TABLE Dim_Date (
    date_sk INT PRIMARY KEY,
    full_date DATE NOT NULL UNIQUE,
    year INT NOT NULL,
    quarter INT NOT NULL,
    month INT NOT NULL,
    month_name VARCHAR(15) NOT NULL,
    day INT NOT NULL,
    INDEX idx_dim_date_yq (year, quarter)
) ENGINE=InnoDB;

CREATE TABLE Dim_Employee (
    emp_sk BIGINT AUTO_INCREMENT PRIMARY KEY,   -- Surrogate key: new ID for every historical version
    emp_nk INT NOT NULL,                        -- Natural key: links back to hr_oltp.employees.employee_id
    emp_code VARCHAR(20) NOT NULL,
    full_name VARCHAR(105) NOT NULL,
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
    -- SCD Type 2 validity window: active rows stay open until '9999-12-31 23:59:59' with is_current = 1
    start_date DATETIME NOT NULL,
    end_date DATETIME NOT NULL DEFAULT '9999-12-31 23:59:59',
    is_current TINYINT(1) NOT NULL DEFAULT 1,
    INDEX idx_dim_emp_nk_curr (emp_nk, is_current),
    INDEX idx_dim_emp_code (emp_code, is_current),
    INDEX idx_dim_emp_dates (emp_nk, start_date, end_date),
    INDEX idx_dim_emp_dept_curr (department_name, is_current)
) ENGINE=InnoDB;

CREATE TABLE Fact_PerformanceReviews (
    review_sk BIGINT AUTO_INCREMENT PRIMARY KEY,
    review_nk BIGINT NOT NULL UNIQUE,
    emp_sk BIGINT NOT NULL,
    dept_sk INT NOT NULL,
    project_sk INT NOT NULL,
    date_sk INT NOT NULL,
    performance_score DECIMAL(4, 2) NOT NULL,
    job_satisfaction INT NOT NULL,
    work_life_balance INT NOT NULL,
    salary_at_review DECIMAL(12, 2) NOT NULL,
    allocation_pct INT NOT NULL DEFAULT 50,
    CONSTRAINT fk_fact_emp FOREIGN KEY (emp_sk)
        REFERENCES Dim_Employee(emp_sk)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_fact_dept FOREIGN KEY (dept_sk)
        REFERENCES Dim_Department(dept_sk)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_fact_proj FOREIGN KEY (project_sk)
        REFERENCES Dim_Project(project_sk)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_fact_date FOREIGN KEY (date_sk)
        REFERENCES Dim_Date(date_sk)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    INDEX idx_fact_emp (emp_sk),
    INDEX idx_fact_dept (dept_sk),
    INDEX idx_fact_proj (project_sk),
    INDEX idx_fact_date (date_sk)
) ENGINE=InnoDB;

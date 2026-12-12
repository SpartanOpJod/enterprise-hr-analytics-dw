-- 02_etl_staging_to_dw.sql
-- Moves data from hr_staging -> hr_oltp -> hr_dw using CTEs and Window Functions.
-- Note on MySQL 8 syntax: INSERT INTO ... WITH cte AS (...) SELECT ... (CTE comes after INSERT).

SET FOREIGN_KEY_CHECKS = 0;

TRUNCATE TABLE hr_dw.Fact_PerformanceReviews;
TRUNCATE TABLE hr_dw.Dim_Employee;
TRUNCATE TABLE hr_dw.Dim_Project;
TRUNCATE TABLE hr_dw.Dim_Department;
TRUNCATE TABLE hr_dw.Dim_Date;

TRUNCATE TABLE hr_oltp.performance_reviews;
TRUNCATE TABLE hr_oltp.assignments;
TRUNCATE TABLE hr_oltp.projects;
TRUNCATE TABLE hr_oltp.employees;
TRUNCATE TABLE hr_oltp.departments;

SET FOREIGN_KEY_CHECKS = 1;

-- 1. Load unique OLTP departments with office locations and budgets
INSERT INTO hr_oltp.departments (department_name, location, budget)
SELECT DISTINCT
    s.department_name,
    CASE s.department_name
        WHEN 'Research & Development' THEN 'Bengaluru Tech Park'
        WHEN 'Sales' THEN 'Mumbai Corporate Tower'
        WHEN 'Human Resources' THEN 'Hyderabad Hub'
        ELSE 'Remote / HQ'
    END AS location,
    CASE s.department_name
        WHEN 'Research & Development' THEN 4500000.00
        WHEN 'Sales' THEN 2800000.00
        WHEN 'Human Resources' THEN 1200000.00
        ELSE 1000000.00
    END AS budget
FROM hr_staging.stg_hr_events s
ORDER BY s.department_name;

-- 2. Load OLTP projects (each project_code maps to one owning department)
INSERT INTO hr_oltp.projects (project_code, project_name, department_id, start_date, end_date, status)
WITH project_base AS (
    SELECT
        s.project_code,
        MAX(s.project_name) AS project_name,
        MIN(s.department_name) AS department_name,
        MIN(s.hire_date) AS earliest_date,
        MAX(COALESCE(s.review_date, s.effective_date)) AS latest_date,
        MAX(s.project_status) AS project_status
    FROM hr_staging.stg_hr_events s
    GROUP BY s.project_code
)
SELECT
    pb.project_code,
    pb.project_name,
    d.department_id,
    GREATEST(pb.earliest_date, '2020-01-01') AS start_date,
    CASE
        WHEN pb.project_status = 'Completed' THEN pb.latest_date
        ELSE DATE_ADD(pb.latest_date, INTERVAL 180 DAY)
    END AS end_date,
    pb.project_status
FROM project_base pb
JOIN hr_oltp.departments d
    ON d.department_name = pb.department_name
ORDER BY pb.project_code;

-- 3. Load OLTP employees: ROW_NUMBER picks only the newest snapshot per emp_code
INSERT INTO hr_oltp.employees (
    emp_code, first_name, last_name, email, gender, age,
    education_field, hire_date, department_id, job_role,
    job_level, monthly_income, overtime, attrition_flag
)
WITH ranked_latest_emp AS (
    SELECT
        s.*,
        ROW_NUMBER() OVER (
            PARTITION BY s.emp_code
            ORDER BY s.effective_date DESC, s.stg_id DESC
        ) AS rn
    FROM hr_staging.stg_hr_events s
)
SELECT
    r.emp_code,
    r.first_name,
    r.last_name,
    r.email,
    r.gender,
    r.age,
    r.education_field,
    r.hire_date,
    d.department_id,
    r.job_role,
    r.job_level,
    r.monthly_income,
    r.overtime,
    r.attrition_flag
FROM ranked_latest_emp r
JOIN hr_oltp.departments d
    ON d.department_name = r.department_name
WHERE r.rn = 1
ORDER BY r.emp_code;

-- 4. Load OLTP employee-to-project assignments
INSERT INTO hr_oltp.assignments (
    employee_id, project_id, role_on_project, allocation_pct, assigned_date
)
WITH agg_assignments AS (
    SELECT
        s.emp_code,
        s.project_code,
        MAX(s.job_role) AS role_on_project,
        MAX(s.allocation_pct) AS allocation_pct,
        MIN(s.effective_date) AS assigned_date
    FROM hr_staging.stg_hr_events s
    GROUP BY s.emp_code, s.project_code
)
SELECT
    e.employee_id,
    p.project_id,
    aa.role_on_project,
    aa.allocation_pct,
    aa.assigned_date
FROM agg_assignments aa
JOIN hr_oltp.employees e ON e.emp_code = aa.emp_code
JOIN hr_oltp.projects p ON p.project_code = aa.project_code;

-- 5. Load OLTP performance reviews (skips pure SCD2 transition rows where review_date is NULL)
INSERT INTO hr_oltp.performance_reviews (
    employee_id, project_id, review_date, performance_score,
    job_satisfaction, work_life_balance, reviewer_notes, is_synced_to_dw
)
SELECT
    e.employee_id,
    p.project_id,
    s.review_date,
    s.performance_score,
    s.job_satisfaction,
    s.work_life_balance,
    CONCAT('Periodic review under ', s.event_type) AS reviewer_notes,
    1 AS is_synced_to_dw
FROM hr_staging.stg_hr_events s
JOIN hr_oltp.employees e ON e.emp_code = s.emp_code
JOIN hr_oltp.projects p ON p.project_code = s.project_code
WHERE s.review_date IS NOT NULL
  AND s.performance_score IS NOT NULL;

-- 6. Populate OLAP Dimensions (Dim_Department, Dim_Project, and calendar Dim_Date)
INSERT INTO hr_dw.Dim_Department (dept_nk, department_name, location, budget)
SELECT department_id, department_name, location, budget
FROM hr_oltp.departments;

INSERT INTO hr_dw.Dim_Project (project_nk, project_code, project_name, status, start_date, end_date)
SELECT project_id, project_code, project_name, status, start_date, end_date
FROM hr_oltp.projects;

SET SESSION cte_max_recursion_depth = 10000;
INSERT INTO hr_dw.Dim_Date (date_sk, full_date, year, quarter, month, month_name, day)
WITH RECURSIVE date_spine AS (
    SELECT DATE('2018-01-01') AS dt
    UNION ALL
    SELECT DATE_ADD(dt, INTERVAL 1 DAY)
    FROM date_spine
    WHERE dt < '2030-12-31'
)
SELECT
    CAST(DATE_FORMAT(dt, '%Y%m%d') AS UNSIGNED) AS date_sk,
    dt AS full_date,
    YEAR(dt) AS year,
    QUARTER(dt) AS quarter,
    MONTH(dt) AS month,
    MONTHNAME(dt) AS month_name,
    DAY(dt) AS day
FROM date_spine;
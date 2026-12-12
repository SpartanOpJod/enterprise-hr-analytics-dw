-- 02_etl_staging_to_dw.sql
-- Moves data from hr_staging -> hr_oltp -> hr_dw using CTEs and Window Functions.
-- Note on MySQL 8 syntax: INSERT INTO ... WITH cte AS (...) SELECT ... (CTE comes after INSERT).

SET SESSION tmp_table_size = 134217728;
SET SESSION max_heap_table_size = 134217728;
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

-- 3. Load OLTP employees: ROW_NUMBER picks only the newest stg_id per emp_code (uses covering index)
INSERT INTO hr_oltp.employees (
    emp_code, first_name, last_name, email, gender, age,
    education_field, hire_date, department_id, job_role,
    job_level, monthly_income, overtime, attrition_flag
)
WITH ranked_latest_emp AS (
    SELECT
        s.stg_id,
        ROW_NUMBER() OVER (
            PARTITION BY s.emp_code
            ORDER BY s.effective_date DESC, s.stg_id DESC
        ) AS rn
    FROM hr_staging.stg_hr_events s
)
SELECT
    s.emp_code,
    s.first_name,
    s.last_name,
    s.email,
    s.gender,
    s.age,
    s.education_field,
    s.hire_date,
    d.department_id,
    s.job_role,
    s.job_level,
    s.monthly_income,
    s.overtime,
    s.attrition_flag
FROM ranked_latest_emp r
JOIN hr_staging.stg_hr_events s
    ON s.stg_id = r.stg_id
JOIN hr_oltp.departments d
    ON d.department_name = s.department_name
WHERE r.rn = 1
ORDER BY s.emp_code;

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

-- 7. Build SCD Type 2 history in Dim_Employee:
--    - LAG() checks if dept, role, level, salary, or attrition actually changed from the prior row
--    - LEAD() finds the next change date so we can close the old row 1 second before it
INSERT INTO hr_dw.Dim_Employee (
    emp_nk, emp_code, full_name, email, gender, age, education_field,
    hire_date, department_name, job_role, job_level, monthly_income,
    overtime, attrition_flag, start_date, end_date, is_current
)
WITH ordered_snapshots AS (
    SELECT
        s.stg_id,
        s.emp_code,
        s.department_name,
        s.job_role,
        s.job_level,
        s.monthly_income,
        s.attrition_flag,
        s.effective_date,
        LAG(s.department_name) OVER (PARTITION BY s.emp_code ORDER BY s.effective_date ASC, s.stg_id ASC) AS prev_dept,
        LAG(s.job_role)        OVER (PARTITION BY s.emp_code ORDER BY s.effective_date ASC, s.stg_id ASC) AS prev_role,
        LAG(s.job_level)       OVER (PARTITION BY s.emp_code ORDER BY s.effective_date ASC, s.stg_id ASC) AS prev_level,
        LAG(s.monthly_income)  OVER (PARTITION BY s.emp_code ORDER BY s.effective_date ASC, s.stg_id ASC) AS prev_income,
        LAG(s.attrition_flag)  OVER (PARTITION BY s.emp_code ORDER BY s.effective_date ASC, s.stg_id ASC) AS prev_attrition
    FROM hr_staging.stg_hr_events s
),
scd2_changes AS (
    SELECT
        stg_id, emp_code, department_name, job_role, job_level,
        monthly_income, attrition_flag, effective_date
    FROM ordered_snapshots
    WHERE prev_dept IS NULL
       OR department_name <> prev_dept
       OR job_role <> prev_role
       OR job_level <> prev_level
       OR monthly_income <> prev_income
       OR attrition_flag <> prev_attrition
),
scd2_ranges AS (
    SELECT
        c.*,
        LEAD(c.effective_date) OVER (
            PARTITION BY c.emp_code
            ORDER BY c.effective_date ASC, c.stg_id ASC
        ) AS next_effective_date
    FROM scd2_changes c
)
SELECT
    e.employee_id AS emp_nk,
    r.emp_code,
    CONCAT(s.first_name, ' ', s.last_name) AS full_name,
    s.email,
    s.gender,
    s.age,
    s.education_field,
    s.hire_date,
    r.department_name,
    r.job_role,
    r.job_level,
    r.monthly_income,
    s.overtime,
    r.attrition_flag,
    CAST(r.effective_date AS DATETIME) AS start_date,
    CASE
        WHEN r.next_effective_date IS NULL THEN CAST('9999-12-31 23:59:59' AS DATETIME)
        WHEN r.next_effective_date <= r.effective_date THEN CAST(CONCAT(r.effective_date, ' 23:59:59') AS DATETIME)
        ELSE DATE_SUB(CAST(r.next_effective_date AS DATETIME), INTERVAL 1 SECOND)
    END AS end_date,
    CASE WHEN r.next_effective_date IS NULL THEN 1 ELSE 0 END AS is_current
FROM scd2_ranges r
JOIN hr_staging.stg_hr_events s
    ON s.stg_id = r.stg_id
JOIN hr_oltp.employees e
    ON e.emp_code = r.emp_code
ORDER BY e.employee_id, r.effective_date, r.stg_id;

-- 8. Load Fact_PerformanceReviews (100,000+ rows):
--    Point-in-time join links each review to the exact Dim_Employee version (and department)
--    that was active on that review_date, preserving accurate historical reporting.
INSERT INTO hr_dw.Fact_PerformanceReviews (
    review_nk, emp_sk, dept_sk, project_sk, date_sk,
    performance_score, job_satisfaction, work_life_balance,
    salary_at_review, allocation_pct
)
SELECT
    pr.review_id AS review_nk,
    de.emp_sk,
    dd.dept_sk,
    dp.project_sk,
    ddt.date_sk,
    pr.performance_score,
    pr.job_satisfaction,
    pr.work_life_balance,
    de.monthly_income AS salary_at_review,
    COALESCE(a.allocation_pct, 50) AS allocation_pct
FROM hr_oltp.performance_reviews pr
JOIN hr_dw.Dim_Employee de
    ON de.emp_nk = pr.employee_id
   AND CAST(CONCAT(pr.review_date, ' 12:00:00') AS DATETIME)
       BETWEEN de.start_date AND de.end_date
JOIN hr_dw.Dim_Department dd
    ON dd.department_name = de.department_name
JOIN hr_dw.Dim_Project dp
    ON dp.project_nk = pr.project_id
JOIN hr_dw.Dim_Date ddt
    ON ddt.full_date = pr.review_date
LEFT JOIN hr_oltp.assignments a
    ON a.employee_id = pr.employee_id
   AND a.project_id = pr.project_id;

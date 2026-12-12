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
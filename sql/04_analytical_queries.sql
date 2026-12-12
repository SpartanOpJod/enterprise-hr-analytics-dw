-- 04_analytical_queries.sql
-- Reference OLAP queries using CTEs and Window Functions (LAG, DENSE_RANK, ROW_NUMBER).
-- Can be run directly in MySQL Workbench; AnalyticsManager uses the same queries.

USE hr_dw;

-- 1. Year-over-Year Performance Trends by Department
WITH yearly_dept_perf AS (
    SELECT
        dt.year,
        dd.department_name,
        ROUND(AVG(f.performance_score), 3) AS avg_performance_score,
        ROUND(AVG(f.job_satisfaction), 2) AS avg_satisfaction,
        COUNT(*) AS total_reviews
    FROM Fact_PerformanceReviews f
    JOIN Dim_Date dt ON f.date_sk = dt.date_sk
    JOIN Dim_Department dd ON f.dept_sk = dd.dept_sk
    GROUP BY dt.year, dd.department_name
)
SELECT
    year,
    department_name,
    avg_performance_score,
    LAG(avg_performance_score) OVER (
        PARTITION BY department_name ORDER BY year
    ) AS prev_year_score,
    ROUND(
        avg_performance_score - LAG(avg_performance_score) OVER (
            PARTITION BY department_name ORDER BY year
        ), 3
    ) AS yoy_change,
    avg_satisfaction,
    total_reviews
FROM yearly_dept_perf
ORDER BY year ASC, department_name ASC;

-- 2. Top-performing active employees by department using DENSE_RANK().
--    Joins historical facts -> de_hist -> de_curr (via emp_nk) so employees keep their past review
--    scores even after a department transfer/promotion; row_cap keeps tied ranks readable.
WITH emp_avg_scores AS (
    SELECT
        de_curr.emp_nk,
        de_curr.emp_code,
        de_curr.full_name,
        de_curr.department_name,
        de_curr.job_role,
        ROUND(AVG(f.performance_score), 3) AS avg_score,
        COUNT(f.review_sk) AS review_count
    FROM Fact_PerformanceReviews f
    JOIN Dim_Employee de_hist ON f.emp_sk = de_hist.emp_sk
    JOIN Dim_Employee de_curr
        ON de_curr.emp_nk = de_hist.emp_nk
       AND de_curr.is_current = 1
       AND de_curr.attrition_flag = 0
    GROUP BY
        de_curr.emp_nk, de_curr.emp_code, de_curr.full_name,
        de_curr.department_name, de_curr.job_role
    HAVING COUNT(f.review_sk) >= 1
),
ranked_employees AS (
    SELECT
        *,
        DENSE_RANK() OVER (
            PARTITION BY department_name
            ORDER BY avg_score DESC, review_count DESC
        ) AS dept_rank,
        ROW_NUMBER() OVER (
            PARTITION BY department_name
            ORDER BY avg_score DESC, review_count DESC, emp_nk ASC
        ) AS row_cap
    FROM emp_avg_scores
)
SELECT
    dept_rank,
    department_name,
    emp_code,
    full_name,
    job_role,
    avg_score,
    review_count
FROM ranked_employees
WHERE dept_rank <= 5 AND row_cap <= 10
ORDER BY department_name, dept_rank, emp_code;
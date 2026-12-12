-- 03_stored_procedures.sql
-- Transactional procedures called by the Python app to keep OLTP and OLAP (SCD2) in sync.

USE hr_dw;

DROP PROCEDURE IF EXISTS sp_onboard_employee;
DROP PROCEDURE IF EXISTS sp_update_employee_scd2;
DROP PROCEDURE IF EXISTS sp_sync_oltp_to_dw;

DELIMITER //

-- 1. Onboard a new employee into OLTP and insert their first active row in Dim_Employee
CREATE PROCEDURE sp_onboard_employee(
    IN p_emp_code VARCHAR(20),
    IN p_first_name VARCHAR(50),
    IN p_last_name VARCHAR(50),
    IN p_email VARCHAR(120),
    IN p_gender VARCHAR(15),
    IN p_age INT,
    IN p_education_field VARCHAR(50),
    IN p_hire_date DATE,
    IN p_department_id INT,
    IN p_job_role VARCHAR(80),
    IN p_job_level INT,
    IN p_monthly_income DECIMAL(12, 2),
    IN p_overtime VARCHAR(5),
    OUT p_employee_id INT
)
BEGIN
    DECLARE v_dept_name VARCHAR(80);
    DECLARE v_start_ts DATETIME;

    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    START TRANSACTION;

    SELECT department_name INTO v_dept_name
    FROM hr_oltp.departments
    WHERE department_id = p_department_id;

    INSERT INTO hr_oltp.employees (
        emp_code, first_name, last_name, email, gender, age,
        education_field, hire_date, department_id, job_role,
        job_level, monthly_income, overtime, attrition_flag
    ) VALUES (
        p_emp_code, p_first_name, p_last_name, p_email, p_gender, p_age,
        p_education_field, p_hire_date, p_department_id, p_job_role,
        p_job_level, p_monthly_income, p_overtime, 0
    );

    SET p_employee_id = LAST_INSERT_ID();
    SET v_start_ts = NOW();

    -- Ensure Dim_Department is synced
    INSERT IGNORE INTO hr_dw.Dim_Department (dept_nk, department_name, location, budget)
    SELECT department_id, department_name, location, budget
    FROM hr_oltp.departments
    WHERE department_id = p_department_id;

    -- Insert initial SCD Type 2 version (is_current = 1)
    INSERT INTO hr_dw.Dim_Employee (
        emp_nk, emp_code, full_name, email, gender, age, education_field,
        hire_date, department_name, job_role, job_level, monthly_income,
        overtime, attrition_flag, start_date, end_date, is_current
    ) VALUES (
        p_employee_id, p_emp_code, CONCAT(p_first_name, ' ', p_last_name),
        p_email, p_gender, p_age, p_education_field, p_hire_date,
        v_dept_name, p_job_role, p_job_level, p_monthly_income,
        p_overtime, 0, v_start_ts, '9999-12-31 23:59:59', 1
    );

    COMMIT;
END //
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

-- 2. Update an employee in OLTP and apply SCD Type 2 in Dim_Employee:
--    If dept/role/level/salary/attrition changed, expire the current row (is_current=0)
--    and insert a new active version (is_current=1) inside one transaction.
CREATE PROCEDURE sp_update_employee_scd2(
    IN p_employee_id INT,
    IN p_new_department_id INT,
    IN p_new_job_role VARCHAR(80),
    IN p_new_job_level INT,
    IN p_new_monthly_income DECIMAL(12, 2),
    IN p_new_overtime VARCHAR(5),
    IN p_new_attrition_flag TINYINT
)
BEGIN
    DECLARE v_curr_emp_sk BIGINT;
    DECLARE v_emp_code VARCHAR(20);
    DECLARE v_full_name VARCHAR(105);
    DECLARE v_email VARCHAR(120);
    DECLARE v_gender VARCHAR(15);
    DECLARE v_age INT;
    DECLARE v_education_field VARCHAR(50);
    DECLARE v_hire_date DATE;
    DECLARE v_old_dept VARCHAR(80);
    DECLARE v_old_role VARCHAR(80);
    DECLARE v_old_level INT;
    DECLARE v_old_income DECIMAL(12, 2);
    DECLARE v_old_attrition TINYINT;
    DECLARE v_old_start_date DATETIME;
    DECLARE v_new_dept VARCHAR(80);
    DECLARE v_change_ts DATETIME;

    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    START TRANSACTION;

    SELECT department_name INTO v_new_dept
    FROM hr_oltp.departments
    WHERE department_id = p_new_department_id;

    IF v_new_dept IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Target department_id does not exist.';
    END IF;

    -- Lock and read active SCD2 row in Dim_Employee
    SELECT
        emp_sk, emp_code, full_name, email, gender, age, education_field,
        hire_date, department_name, job_role, job_level, monthly_income,
        attrition_flag, start_date
    INTO
        v_curr_emp_sk, v_emp_code, v_full_name, v_email, v_gender, v_age, v_education_field,
        v_hire_date, v_old_dept, v_old_role, v_old_level, v_old_income,
        v_old_attrition, v_old_start_date
    FROM hr_dw.Dim_Employee
    WHERE emp_nk = p_employee_id AND is_current = 1
    LIMIT 1
    FOR UPDATE;

    -- Update operational OLTP row
    UPDATE hr_oltp.employees
    SET
        department_id = p_new_department_id,
        job_role = p_new_job_role,
        job_level = p_new_job_level,
        monthly_income = p_new_monthly_income,
        overtime = p_new_overtime,
        attrition_flag = p_new_attrition_flag
    WHERE employee_id = p_employee_id;

    IF v_curr_emp_sk IS NULL THEN
        -- Fallback if employee wasn't in Dim_Employee yet
        INSERT INTO hr_dw.Dim_Employee (
            emp_nk, emp_code, full_name, email, gender, age, education_field,
            hire_date, department_name, job_role, job_level, monthly_income,
            overtime, attrition_flag, start_date, end_date, is_current
        )
        SELECT
            e.employee_id, e.emp_code, CONCAT(e.first_name, ' ', e.last_name),
            e.email, e.gender, e.age, e.education_field, e.hire_date,
            v_new_dept, e.job_role, e.job_level, e.monthly_income,
            e.overtime, e.attrition_flag, NOW(), '9999-12-31 23:59:59', 1
        FROM hr_oltp.employees e
        WHERE e.employee_id = p_employee_id;
    -- Guard against two rapid updates in the same second causing end_date < start_date
    ELSEIF (
        v_old_dept <> v_new_dept
        OR v_old_role <> p_new_job_role
        OR v_old_level <> p_new_job_level
        OR v_old_income <> p_new_monthly_income
        OR v_old_attrition <> p_new_attrition_flag
    ) THEN
        SET v_change_ts = NOW();
        IF v_change_ts <= v_old_start_date THEN
            SET v_change_ts = DATE_ADD(v_old_start_date, INTERVAL 1 SECOND);
        END IF;

        -- Expire old active row 1 second before the new version starts
        UPDATE hr_dw.Dim_Employee
        SET
            end_date = DATE_SUB(v_change_ts, INTERVAL 1 SECOND),
            is_current = 0
        WHERE emp_sk = v_curr_emp_sk;

        -- Insert the new active version
        INSERT INTO hr_dw.Dim_Employee (
            emp_nk, emp_code, full_name, email, gender, age, education_field,
            hire_date, department_name, job_role, job_level, monthly_income,
            overtime, attrition_flag, start_date, end_date, is_current
        ) VALUES (
            p_employee_id, v_emp_code, v_full_name, v_email, v_gender, v_age,
            v_education_field, v_hire_date, v_new_dept, p_new_job_role,
            p_new_job_level, p_new_monthly_income, p_new_overtime,
            p_new_attrition_flag, v_change_ts, '9999-12-31 23:59:59', 1
        );
    ELSE
        -- Only non-SCD2 attribute (overtime) changed
        UPDATE hr_dw.Dim_Employee
        SET overtime = p_new_overtime
        WHERE emp_sk = v_curr_emp_sk;
    END IF;

    COMMIT;
END //
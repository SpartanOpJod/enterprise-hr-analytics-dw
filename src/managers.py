"""Data Access Layer (DAL) managers.

All manager classes inherit directly from DatabaseConnection so they reuse the
same Singleton pool, query helpers, and try-except transaction handling.
"""

from __future__ import annotations

from datetime import date
import re
from typing import Any

import pandas as pd

from src.db_manager import DatabaseConnection
from src.models import Employee, Project, Review


class EmployeeManager(DatabaseConnection):
    """Handles OLTP employee CRUD and Data Warehouse SCD Type 2 operations."""

    def get_departments(self) -> list[dict[str, Any]]:
        """Return all departments from OLTP."""
        try:
            query = """
                SELECT department_id, department_name, location, budget
                FROM hr_oltp.departments
                ORDER BY department_name
            """
            return self.fetch_all(query)
        except Exception as exc:
            raise RuntimeError(f"Failed to load departments: {exc}") from exc

    def get_job_roles(self) -> list[str]:
        """Return distinct job roles currently present in OLTP."""
        try:
            rows = self.fetch_all(
                "SELECT DISTINCT job_role FROM hr_oltp.employees ORDER BY job_role"
            )
            roles = [r["job_role"] for r in rows]
            return roles or [
                "Research Scientist",
                "Laboratory Technician",
                "Sales Executive",
                "Sales Representative",
                "Healthcare Representative",
                "Manufacturing Director",
                "Research Director",
                "Human Resources",
                "Manager",
            ]
        except Exception as exc:
            raise RuntimeError(f"Failed to fetch job roles: {exc}") from exc

    def generate_next_emp_code(self) -> str:
        """Generate the next sequential employee code (e.g. EMP26001)."""
        try:
            row = self.fetch_one("SELECT COALESCE(MAX(employee_id), 0) + 1 AS next_id FROM hr_oltp.employees")
            next_id = int(row["next_id"]) if row else 1
            return f"EMP{next_id:05d}"
        except Exception as exc:
            raise RuntimeError(f"Failed to generate employee code: {exc}") from exc

    def search_employees(self, search_term: str = "", limit: int = 100) -> list[dict[str, Any]]:
        """Search employees in OLTP with department info."""
        try:
            term = search_term.strip()
            base_select = """
                SELECT
                    e.employee_id,
                    e.emp_code,
                    CONCAT(e.first_name, ' ', e.last_name) AS full_name,
                    e.first_name,
                    e.last_name,
                    e.email,
                    e.department_id,
                    d.department_name,
                    e.job_role,
                    e.job_level,
                    e.monthly_income,
                    e.overtime,
                    e.attrition_flag,
                    e.hire_date
                FROM hr_oltp.employees e
                JOIN hr_oltp.departments d ON e.department_id = d.department_id
            """
            # Separate fast PK-ordered path when no search term is typed
            if not term:
                query = f"{base_select} ORDER BY e.employee_id DESC LIMIT %s"
                return self.fetch_all(query, (int(limit),))

            like = f"%{term}%"
            query = f"""
                {base_select}
                WHERE e.emp_code LIKE %s
                   OR CONCAT(e.first_name, ' ', e.last_name) LIKE %s
                   OR e.email LIKE %s
                ORDER BY e.employee_id DESC
                LIMIT %s
            """
            return self.fetch_all(query, (like, like, like, int(limit)))
        except Exception as exc:
            raise RuntimeError(f"Failed to search employees: {exc}") from exc

    def get_employee_by_id(self, employee_id: int) -> dict[str, Any] | None:
        """Fetch a single employee's current OLTP details."""
        try:
            query = """
                SELECT
                    e.*,
                    d.department_name
                FROM hr_oltp.employees e
                JOIN hr_oltp.departments d ON e.department_id = d.department_id
                WHERE e.employee_id = %s
            """
            return self.fetch_one(query, (int(employee_id),))
        except Exception as exc:
            raise RuntimeError(f"Failed to fetch employee {employee_id}: {exc}") from exc

    def onboard_employee(self, emp: Employee) -> int:
        """Onboard a new employee to OLTP and create initial SCD Type 2 row in DW."""
        emp.validate()
        try:
            args = (
                emp.emp_code.strip(),
                emp.first_name.strip(),
                emp.last_name.strip(),
                emp.email.strip(),
                emp.gender,
                int(emp.age),
                emp.education_field,
                emp.hire_date,
                int(emp.department_id),
                emp.job_role,
                int(emp.job_level),
                float(emp.monthly_income),
                emp.overtime,
                0,
            )
            result = self.call_procedure("hr_dw.sp_onboard_employee", args)
            new_emp_id = int(result[-1])
            emp.employee_id = new_emp_id
            return new_emp_id
        except Exception as exc:
            raise RuntimeError(f"Failed to onboard employee: {exc}") from exc

    def update_employee_scd2(
        self,
        employee_id: int,
        new_department_id: int,
        new_job_role: str,
        new_job_level: int,
        new_monthly_income: float,
        new_overtime: str = "No",
        new_attrition_flag: int = 0,
    ) -> None:
        """Update OLTP employee and trigger SCD Type 2 versioning in hr_dw.Dim_Employee."""
        # Business validation before hitting MySQL; the stored procedure handles the transaction
        if float(new_monthly_income) < 500 or float(new_monthly_income) > 1_000_000:
            raise ValueError("Monthly income must be between $500 and $1,000,000.")
        if not (1 <= int(new_job_level) <= 5):
            raise ValueError("Job level must be between 1 and 5.")
        try:
            args = (
                int(employee_id),
                int(new_department_id),
                new_job_role.strip(),
                int(new_job_level),
                float(new_monthly_income),
                new_overtime,
                int(new_attrition_flag),
            )
            self.call_procedure("hr_dw.sp_update_employee_scd2", args)
        except Exception as exc:
            raise RuntimeError(f"Failed to execute SCD Type 2 update: {exc}") from exc

    def get_scd2_history(self, employee_id: int) -> pd.DataFrame:
        """Return full SCD Type 2 version history for an employee from Dim_Employee."""
        try:
            query = """
                SELECT
                    emp_sk,
                    emp_nk,
                    emp_code,
                    full_name,
                    department_name,
                    job_role,
                    job_level,
                    monthly_income,
                    attrition_flag,
                    start_date,
                    end_date,
                    is_current
                FROM hr_dw.Dim_Employee
                WHERE emp_nk = %s
                ORDER BY start_date ASC, emp_sk ASC
            """
            return self.fetch_dataframe(query, (int(employee_id),))
        except Exception as exc:
            raise RuntimeError(f"Failed to fetch SCD2 history: {exc}") from exc

    def get_employees_with_history(self, limit: int = 50) -> list[dict[str, Any]]:
        """List employees who have multiple SCD Type 2 versions for easy inspection."""
        try:
            query = """
                SELECT
                    de.emp_nk AS employee_id,
                    MAX(de.emp_code) AS emp_code,
                    MAX(de.full_name) AS full_name,
                    COUNT(*) AS version_count
                FROM hr_dw.Dim_Employee de
                GROUP BY de.emp_nk
                HAVING COUNT(*) > 1
                ORDER BY version_count DESC, employee_id DESC
                LIMIT %s
            """
            return self.fetch_all(query, (int(limit),))
        except Exception as exc:
            raise RuntimeError(f"Failed to fetch employees with SCD2 history: {exc}") from exc

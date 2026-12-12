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

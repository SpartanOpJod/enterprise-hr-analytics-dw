"""Domain entity classes (Employee, Project, Review).

Keeping validation and simple business rules on the entity classes keeps
the Streamlit UI and database managers clean and focused.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date


VALID_PROJECT_STATUSES = ("Active", "Completed", "Delayed", "On Hold")


@dataclass
class Employee:
    """Represents an Employee entity with validation and HR domain behaviors."""

    emp_code: str
    first_name: str
    last_name: str
    email: str
    gender: str
    age: int
    education_field: str
    hire_date: date
    department_id: int
    job_role: str
    job_level: int
    monthly_income: float
    overtime: str = "No"
    attrition_flag: int = 0
    employee_id: int | None = None

    @property
    def full_name(self) -> str:
        return f"{self.first_name.strip()} {self.last_name.strip()}".strip()

    def validate(self) -> None:
        """Validate core employee business rules and input formats before persistence."""
        code = self.emp_code.strip()
        if not re.match(r"^EMP\d{4,}$", code):
            raise ValueError(
                "Invalid Employee Code format. Expected 'EMP' followed by digits (e.g., EMP26001)."
            )
        name_pattern = r"^[A-Za-z][A-Za-z\s'\-\.]{0,49}$"
        if not re.match(name_pattern, self.first_name.strip()) or not re.match(
            name_pattern, self.last_name.strip()
        ):
            raise ValueError(
                "First and Last Name must contain letters only (no numbers or special symbols)."
            )
        if not re.match(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$", self.email.strip()):
            raise ValueError(f"Invalid email format: {self.email}")
        if self.gender not in ("Male", "Female", "Other"):
            raise ValueError("Gender must be Male, Female, or Other.")
        if not (18 <= int(self.age) <= 80):
            raise ValueError("Employee age must be between 18 and 80.")
        if not (1 <= int(self.job_level) <= 5):
            raise ValueError("Job level must be between 1 and 5.")
        if not (500.0 <= float(self.monthly_income) <= 1_000_000.0):
            raise ValueError("Monthly income must be between $500 and $1,000,000.")
        if self.overtime not in ("Yes", "No"):
            raise ValueError("Overtime must be 'Yes' or 'No'.")

    def annual_salary(self) -> float:
        """Return annualized compensation."""
        return round(float(self.monthly_income) * 12.0, 2)

    def calculate_attrition_risk(
        self, job_satisfaction: int = 3, work_life_balance: int = 3
    ) -> str:
        """Simple rule-based risk score (High/Medium/Low) from overtime, pay, and satisfaction."""
        risk_points = 0
        if self.overtime == "Yes":
            risk_points += 2
        if float(self.monthly_income) < 4000:
            risk_points += 1
        if job_satisfaction <= 2:
            risk_points += 2
        if work_life_balance <= 2:
            risk_points += 1

        if risk_points >= 4:
            return "High"
        if risk_points >= 2:
            return "Medium"
        return "Low"

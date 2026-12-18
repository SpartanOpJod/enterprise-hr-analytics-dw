"""Domain entity classes (Employee, Project, Review).

Keeping validation and simple business rules on the entity classes keeps
the Streamlit UI and database managers clean and focused.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date


VALID_PROJECT_STATUSES = ("Active", "Completed", "Delayed", "On Hold")

ADMIN_ROLE = "Admin / HR Lead"
HR_ROLE = "HR Operations"
VIEWER_ROLE = "Viewer / Analyst"

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    ADMIN_ROLE: frozenset(
        {
            "view_analytics",
            "update_employee",
            "onboard_employee",
            "manage_projects",
            "submit_review",
            "manage_db",
            "manage_users",
        }
    ),
    HR_ROLE: frozenset(
        {
            "view_analytics",
            "onboard_employee",
            "manage_projects",
            "submit_review",
        }
    ),
    VIEWER_ROLE: frozenset({"view_analytics"}),
}


@dataclass(frozen=True)
class UserSession:
    """Authenticated user identity and role-based permission helper."""

    user_id: int
    username: str
    display_name: str
    role_name: str

    def can(self, permission: str) -> bool:
        """Return True if the user's role grants the requested permission."""
        return permission in ROLE_PERMISSIONS.get(self.role_name, frozenset())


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
        if int(self.attrition_flag) not in (0, 1):
            raise ValueError("Attrition flag must be 0 (Active) or 1 (Attrited).")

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


@dataclass
class Project:
    """Represents a Project entity and bottleneck evaluation rules."""

    project_code: str
    project_name: str
    department_id: int
    start_date: date
    end_date: date | None = None
    status: str = "Active"
    project_id: int | None = None

    def validate(self) -> None:
        """Validate project fields, formats, and date boundaries."""
        if not re.match(r"^PRJ-[A-Z0-9]+(?:-[A-Z0-9]+)*$", self.project_code.strip()):
            raise ValueError(
                "Invalid Project Code format. Expected uppercase 'PRJ-...' (e.g., PRJ-ENT-019)."
            )
        if not re.match(r"^(?=.*[A-Za-z])[A-Za-z0-9\s\-_&():/]{3,100}$", self.project_name.strip()):
            raise ValueError(
                "Project Name must be 3-100 characters and contain letters (cannot be numbers only)."
            )
        if self.status not in VALID_PROJECT_STATUSES:
            raise ValueError(f"Project status must be one of {VALID_PROJECT_STATUSES}.")
        if self.end_date is not None and self.end_date < self.start_date:
            raise ValueError("Project end date cannot be earlier than start date.")

    def is_bottleneck(self, avg_allocation_pct: float, avg_performance_score: float) -> bool:
        """Identify potential project delivery bottlenecks."""
        return (
            self.status == "Delayed"
            or (avg_allocation_pct >= 75.0 and avg_performance_score < 3.4)
        )


@dataclass
class Review:
    """Represents a Performance Review entity."""

    employee_id: int
    project_id: int
    review_date: date
    performance_score: float
    job_satisfaction: int
    work_life_balance: int
    reviewer_notes: str = ""
    review_id: int | None = None

    def validate(self) -> None:
        """Validate review date, performance scores, rating bounds, and reviewer notes."""
        if self.review_date > date.today():
            raise ValueError(
                f"Review date ({self.review_date}) cannot be in the future."
            )
        if not (1.0 <= float(self.performance_score) <= 5.0):
            raise ValueError("Performance score must be between 1.0 and 5.0.")
        if not (1 <= int(self.job_satisfaction) <= 4):
            raise ValueError("Job satisfaction must be between 1 and 4.")
        if not (1 <= int(self.work_life_balance) <= 4):
            raise ValueError("Work-life balance must be between 1 and 4.")
        notes = self.reviewer_notes.strip()
        if notes and (len(notes) < 3 or len(notes) > 255 or not re.search(r"[A-Za-z]", notes)):
            raise ValueError(
                "Reviewer notes must be 3-255 characters and contain descriptive text."
            )

    def performance_tier(self) -> str:
        """Categorize the numeric review score."""
        if self.performance_score >= 4.0:
            return "Exceeds Expectations"
        if self.performance_score >= 3.0:
            return "Meets Expectations"
        return "Needs Improvement"

"""Data synthesizer for scaling the IBM HR CSV to 100,000+ rows with SCD2 history.

How it works:
1. Reads the 1,470-row IBM HR Attrition CSV as a realistic baseline.
2. Samples 26,000 employees with Faker names/emails and 4 annual reviews each (104,000 reviews).
3. Gives ~25% of employees a mid-career promotion, transfer, or pay bump on an earlier
   effective_date so the SQL ETL builds genuine multi-version SCD Type 2 history.
"""

from __future__ import annotations

import argparse
import re
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
from faker import Faker

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.db_manager import DatabaseConnection  # noqa: E402


PROJECT_CATALOG: dict[str, list[tuple[str, str, str]]] = {
    "Research & Development": [
        ("PRJ-RD-01", "Cloud DW Migration", "Active"),
        ("PRJ-RD-02", "AI Attrition Predictor", "Active"),
        ("PRJ-RD-03", "Core API Modernization", "Delayed"),
        ("PRJ-RD-04", "Telemetry Lakehouse", "Completed"),
        ("PRJ-RD-05", "Zero-Trust Auth Rollout", "Delayed"),
        ("PRJ-RD-06", "Automated QA Grid", "On Hold"),
    ],
    "Sales": [
        ("PRJ-SL-01", "EMEA Enterprise Expansion", "Active"),
        ("PRJ-SL-02", "CRM Funnel Redesign", "Delayed"),
        ("PRJ-SL-03", "Partner Channel Portal", "Completed"),
        ("PRJ-SL-04", "APAC Mid-Market Push", "Active"),
        ("PRJ-SL-05", "Renewal Playbook Automation", "Active"),
        ("PRJ-SL-06", "Key Account Tiering", "On Hold"),
    ],
    "Human Resources": [
        ("PRJ-HR-01", "HRIS Self-Service Portal", "Active"),
        ("PRJ-HR-02", "Campus Hiring Pipeline", "Completed"),
        ("PRJ-HR-03", "360 Review Digitization", "Delayed"),
        ("PRJ-HR-04", "Onboarding Experience Revamp", "Active"),
        ("PRJ-HR-05", "Compensation Benchmarking", "Completed"),
        ("PRJ-HR-06", "Hybrid Workforce Policy", "On Hold"),
    ],
}

ROLE_PROMOTION_MAP: dict[str, tuple[str, str]] = {
    "Sales Representative": ("Sales", "Sales Executive"),
    "Sales Executive": ("Sales", "Manager"),
    "Laboratory Technician": ("Research & Development", "Research Scientist"),
    "Research Scientist": ("Research & Development", "Research Director"),
    "Healthcare Representative": ("Research & Development", "Manufacturing Director"),
    "Human Resources": ("Human Resources", "Manager"),
}

TRANSFER_TARGETS: dict[str, tuple[str, str]] = {
    "Sales": ("Research & Development", "Healthcare Representative"),
    "Research & Development": ("Sales", "Sales Executive"),
    "Human Resources": ("Sales", "Sales Executive"),
}


class DataSynthesizer:
    """Object-Oriented synthesizer scaling IBM HR data to 100k+ rows with SCD2 history."""

    def __init__(
        self,
        source_csv: Path | None = None,
        num_employees: int = 26000,
        seed: int = 42,
    ) -> None:
        self.source_csv = source_csv or (
            PROJECT_ROOT / "data" / "WA_Fn-UseC_-HR-Employee-Attrition.csv"
        )
        self.num_employees = num_employees
        self.seed = seed
        self.rng = np.random.default_rng(seed)
        self.fake = Faker()
        Faker.seed(seed)

    def load_base_dataset(self) -> pd.DataFrame:
        """Read the base IBM HR CSV file."""
        if not self.source_csv.exists():
            raise FileNotFoundError(
                f"Base dataset not found at {self.source_csv}. "
                "Please place WA_Fn-UseC_-HR-Employee-Attrition.csv in data/."
            )
        return pd.read_csv(self.source_csv)

    @staticmethod
    def _sanitize_slug(text: str) -> str:
        cleaned = re.sub(r"[^a-zA-Z]", "", text).lower()
        return cleaned or "user"

    def synthesize_events(self) -> pd.DataFrame:
        """Scale base IBM rows into 100k+ staging events with SCD2 history."""
        base_df = self.load_base_dataset()
        n = self.num_employees

        sampled_idx = self.rng.integers(0, len(base_df), size=n)
        sampled = base_df.iloc[sampled_idx].reset_index(drop=True)

        # Build clean unique names and emails
        first_pool = [self.fake.first_name() for _ in range(3000)]
        last_pool = [self.fake.last_name() for _ in range(3000)]
        first_names = self.rng.choice(first_pool, size=n)
        last_names = self.rng.choice(last_pool, size=n)

        hire_start = date(2020, 1, 5)
        hire_offsets = self.rng.integers(0, 700, size=n)

        # ~25% of employees receive a historical SCD2 state change (2023 or 2024)
        change_flags = self.rng.random(size=n) < 0.25
        change_kinds = self.rng.choice(
            ["PROMOTION", "TRANSFER", "SALARY_REVISION"],
            size=n,
            p=[0.40, 0.30, 0.30],
        )
        change_date_choices = [date(2023, 7, 15), date(2024, 1, 15), date(2024, 7, 15)]
        change_date_idx = self.rng.integers(0, len(change_date_choices), size=n)

        review_years = [2022, 2023, 2024, 2025]
        rows: list[tuple] = []

        for i in range(n):
            row = sampled.iloc[i]
            emp_code = f"EMP{i + 1:05d}"
            f_name = str(first_names[i])
            l_name = str(last_names[i])
            email = (
                f"{self._sanitize_slug(f_name)}.{self._sanitize_slug(l_name)}"
                f".{i + 1}@enterprise.com"
            )
            gender = str(row["Gender"])
            age = int(np.clip(int(row["Age"]) + int(self.rng.integers(-2, 3)), 21, 64))
            edu_field = str(row["EducationField"])
            hire_dt = hire_start + timedelta(days=int(hire_offsets[i]))

            init_dept = str(row["Department"])
            init_role = str(row["JobRole"])
            init_level = int(row["JobLevel"])
            income_jitter = float(self.rng.uniform(0.92, 1.08))
            init_income = round(max(2200.0, float(row["MonthlyIncome"]) * income_jitter), 2)
            overtime = str(row["OverTime"])
            attrition_flag = 1 if str(row["Attrition"]).strip().lower() == "yes" else 0

            base_perf = float(row["PerformanceRating"])
            base_sat = int(row["JobSatisfaction"])
            base_wlb = int(row["WorkLifeBalance"])

            # Assign a primary project in initial department
            dept_projects = PROJECT_CATALOG[init_dept]
            proj_code, proj_name, proj_status = dept_projects[
                int(self.rng.integers(0, len(dept_projects)))
            ]
            alloc_pct = int(
                self.rng.choice([50, 75, 100] if proj_status == "Delayed" else [25, 50, 75])
            )

            has_change = bool(change_flags[i])
            chg_date = change_date_choices[int(change_date_idx[i])] if has_change else None
            chg_kind = str(change_kinds[i]) if has_change else ""

            new_dept = init_dept
            new_role = init_role
            new_level = init_level
            new_income = init_income
            new_proj_code, new_proj_name, new_proj_status = proj_code, proj_name, proj_status

            if has_change:
                if chg_kind == "TRANSFER":
                    target_dept, target_role = TRANSFER_TARGETS[init_dept]
                    new_dept = target_dept
                    new_role = target_role
                    new_income = round(init_income * float(self.rng.uniform(1.04, 1.12)), 2)
                    t_projects = PROJECT_CATALOG[new_dept]
                    new_proj_code, new_proj_name, new_proj_status = t_projects[
                        int(self.rng.integers(0, len(t_projects)))
                    ]
                elif chg_kind == "PROMOTION":
                    if init_role in ROLE_PROMOTION_MAP:
                        new_dept, new_role = ROLE_PROMOTION_MAP[init_role]
                    new_level = min(5, init_level + 1)
                    new_income = round(init_income * float(self.rng.uniform(1.15, 1.25)), 2)
                else:  # SALARY_REVISION
                    new_income = round(init_income * float(self.rng.uniform(1.08, 1.18)), 2)

                # Emit explicit historical SCD2 transition snapshot (no duplicate review)
                rows.append((
                    emp_code, f_name, l_name, email, gender, age, edu_field, hire_dt,
                    new_dept, new_role, new_level, new_income, overtime, attrition_flag,
                    new_proj_code, new_proj_name, new_proj_status, alloc_pct,
                    None, None, None, None, chg_date, chg_kind,
                ))

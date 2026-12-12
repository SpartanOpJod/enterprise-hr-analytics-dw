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

        # Keep review days strictly before 2023-07-15 or after 2024-07-15 so each review
        # cleanly falls into either the pre-change or post-change SCD Type 2 window.
            for yr in review_years:
                if yr == 2023:
                    # Keep 2023 review strictly before 2023-07-15 change date
                    rev_day = int(self.rng.integers(15, 165))
                elif yr == 2024:
                    # Keep 2024 review strictly after 2024-07-15 change date
                    rev_day = int(self.rng.integers(210, 350))
                else:
                    rev_day = int(self.rng.integers(20, 340))
                rev_date = date(yr, 1, 1) + timedelta(days=rev_day)

                # Choose state active on rev_date
                if has_change and chg_date is not None and rev_date >= chg_date:
                    eff_dt = chg_date
                    cur_dept, cur_role, cur_level, cur_income = (
                        new_dept, new_role, new_level, new_income
                    )
                    p_code, p_name, p_status = new_proj_code, new_proj_name, new_proj_status
                else:
                    eff_dt = hire_dt
                    cur_dept, cur_role, cur_level, cur_income = (
                        init_dept, init_role, init_level, init_income
                    )
                    p_code, p_name, p_status = proj_code, proj_name, proj_status

                # Add a slight YoY upward drift and realistic dip on high-allocation delayed projects
                yr_bump = (yr - 2022) * 0.06
                bottleneck_adj = -0.25 if (p_status == "Delayed" and alloc_pct >= 75) else 0.0
                perf_score = round(
                    float(np.clip(base_perf + yr_bump + bottleneck_adj + self.rng.normal(0.1, 0.35), 1.5, 5.0)),
                    2,
                )
                sat = int(np.clip(base_sat + int(self.rng.choice([-1, 0, 0, 1])), 1, 4))
                wlb = int(
                    np.clip(
                        base_wlb - (1 if overtime == "Yes" else 0) + int(self.rng.choice([0, 0, 1])),
                        1,
                        4,
                    )
                )

                rows.append((
                    emp_code, f_name, l_name, email, gender, age, edu_field, hire_dt,
                    cur_dept, cur_role, cur_level, cur_income, overtime, attrition_flag,
                    p_code, p_name, p_status, alloc_pct,
                    rev_date, perf_score, sat, wlb, eff_dt, "ANNUAL_REVIEW",
                ))

        columns = [
            "emp_code", "first_name", "last_name", "email", "gender", "age",
            "education_field", "hire_date", "department_name", "job_role",
            "job_level", "monthly_income", "overtime", "attrition_flag",
            "project_code", "project_name", "project_status", "allocation_pct",
            "review_date", "performance_score", "job_satisfaction",
            "work_life_balance", "effective_date", "event_type",
        ]
        return pd.DataFrame(rows, columns=columns)

    def run_full_pipeline(self, save_csv: bool = False) -> dict[str, int]:
        """Run DDL -> synthesize 100k+ rows -> bulk load staging -> SQL ETL -> Procedures."""
        t0 = time.perf_counter()
        print("Step 1/5: Generating 100k+ synthesized rows and SCD2 events...")
        df = self.synthesize_events()
        print(f"          Generated {len(df):,} rows in {time.perf_counter() - t0:.2f}s.")

        if save_csv:
            out_path = PROJECT_ROOT / "data" / "synthesized_hr_events.csv"
            df.to_csv(out_path, index=False)
            print(f"          Saved CSV to {out_path}")

        db = DatabaseConnection()

        print("Step 2/5: Creating staging, OLTP, and OLAP tables...")
        db.execute_sql_file(PROJECT_ROOT / "sql" / "01_ddl_schemas.sql")

        print("Step 3/5: Bulk loading rows into hr_staging.stg_hr_events...")
        insert_sql = """
            INSERT INTO hr_staging.stg_hr_events (
                emp_code, first_name, last_name, email, gender, age,
                education_field, hire_date, department_name, job_role,
                job_level, monthly_income, overtime, attrition_flag,
                project_code, project_name, project_status, allocation_pct,
                review_date, performance_score, job_satisfaction,
                work_life_balance, effective_date, event_type
            ) VALUES (
                %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s,
                %s, %s, %s, %s,
                %s, %s, %s, %s,
                %s, %s, %s,
                %s, %s, %s
            )
        """
        # Convert pandas NaN/NaT to Python None cleanly for mysql-connector
        records = [
            tuple(None if pd.isna(val) else val for val in row)
            for row in df.itertuples(index=False, name=None)
        ]
        t_load = time.perf_counter()
        db.execute_many(insert_sql, records, batch_size=5000)
        print(f"      Bulk loaded {len(records):,} rows in {time.perf_counter() - t_load:.2f}s.")

        print("Step 4/5: Running SQL ETL (staging -> OLTP -> OLAP Star Schema)...")
        t_etl = time.perf_counter()
        db.execute_sql_file(PROJECT_ROOT / "sql" / "02_etl_staging_to_dw.sql")
        print(f"          ETL completed in {time.perf_counter() - t_etl:.2f}s.")

        print("Step 5/5: Installing stored procedures...")
        db.execute_sql_file(PROJECT_ROOT / "sql" / "03_stored_procedures.sql")

        counts = {
            "staging_rows": db.fetch_one("SELECT COUNT(*) AS c FROM hr_staging.stg_hr_events")["c"],
            "oltp_employees": db.fetch_one("SELECT COUNT(*) AS c FROM hr_oltp.employees")["c"],
            "oltp_reviews": db.fetch_one("SELECT COUNT(*) AS c FROM hr_oltp.performance_reviews")["c"],
            "dw_dim_emp_total": db.fetch_one("SELECT COUNT(*) AS c FROM hr_dw.Dim_Employee")["c"],
            "dw_dim_emp_current": db.fetch_one(
                "SELECT COUNT(*) AS c FROM hr_dw.Dim_Employee WHERE is_current = 1"
            )["c"],
            "dw_dim_emp_historical": db.fetch_one(
                "SELECT COUNT(*) AS c FROM hr_dw.Dim_Employee WHERE is_current = 0"
            )["c"],
            "dw_fact_reviews": db.fetch_one(
                "SELECT COUNT(*) AS c FROM hr_dw.Fact_PerformanceReviews"
            )["c"],
        }
        print("\nPipeline Complete! Summary Row Counts:")
        for key, val in counts.items():
            print(f"  - {key}: {val:,}")
        return counts


def main() -> None:
    parser = argparse.ArgumentParser(description="HR Data Synthesizer & Warehouse Loader")
    parser.add_argument("--employees", type=int, default=26000, help="Number of unique employees")
    parser.add_argument("--generate-only", action="store_true", help="Synthesize without DB load")
    parser.add_argument("--save-csv", action="store_true", help="Write synthesized CSV to data/")
    args = parser.parse_args()

    synth = DataSynthesizer(num_employees=args.employees)
    if args.generate_only:
        t0 = time.perf_counter()
        df = synth.synthesize_events()
        elapsed = time.perf_counter() - t0
        review_rows = int(df["review_date"].notna().sum())
        scd_events = int((df["event_type"] != "ANNUAL_REVIEW").sum())
        print(f"Synthesized {len(df):,} total rows in {elapsed:.2f}s")
        print(f"Unique employees: {df['emp_code'].nunique():,}")
        print(f"Review rows: {review_rows:,}")
        print(f"SCD2 transition events: {scd_events:,}")
        if args.save_csv:
            out_path = PROJECT_ROOT / "data" / "synthesized_hr_events.csv"
            df.to_csv(out_path, index=False)
            print(f"Saved to {out_path}")
    else:
        synth.run_full_pipeline(save_csv=args.save_csv)


if __name__ == "__main__":
    main()

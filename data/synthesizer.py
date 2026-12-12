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

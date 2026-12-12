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

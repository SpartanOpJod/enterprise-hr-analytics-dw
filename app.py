"""Streamlit UI for HR Operations (OLTP + SCD Type 2) and Executive Analytics (OLAP)."""

from __future__ import annotations

from datetime import date
from typing import Any

import altair as alt
import streamlit as st

from src.db_manager import DatabaseConnection
from src.managers import AnalyticsManager, EmployeeManager, ProjectManager, ReviewManager
from src.models import Employee, Project, Review, VALID_PROJECT_STATUSES


st.set_page_config(
    page_title="Employee Analytics & Data Warehouse",
    page_icon="📊",
    layout="wide",
)

st.markdown(
    """
    <style>
    [data-testid="stMetric"] {
        background-color: #161B22;
        border: 1px solid #263042;
        border-radius: 10px;
        padding: 14px 16px;
    }
    [data-testid="stMetricLabel"] {
        color: #94A3B8 !important;
    }
    [data-testid="stMetricValue"] {
        color: #F8FAFC !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

DEPT_PALETTE = ["#38BDF8", "#34D399", "#F59E0B"]
OVERTIME_PALETTE = ["#38BDF8", "#F87171"]
STATUS_PALETTE = ["#38BDF8", "#34D399", "#F87171", "#A78BFA"]


def _as_str(value: str | None, default: str = "") -> str:
    """Safely narrow optional Streamlit selectbox return values."""
    return value if value is not None else default


def _as_date(value: Any, default: date | None = None) -> date:
    """Safely narrow Streamlit date_input return values to a single date."""
    if isinstance(value, date):
        return value
    if isinstance(value, (tuple, list)) and value and isinstance(value[0], date):
        return value[0]
    return default or date.today()


def style_dark_chart(chart: alt.Chart) -> Any:
    """Style Altair charts for dark mode (pass theme=None to st.altair_chart so this isn't overridden)."""
    return (
        chart.properties(background="#161B22", padding={"left": 12, "right": 12, "top": 12, "bottom": 12})
        .configure_view(stroke="#263042", strokeWidth=1)
        .configure_axis(
            labelColor="#CBD5E1",
            titleColor="#F8FAFC",
            gridColor="#263042",
            domainColor="#334155",
            tickColor="#334155",
            labelFontSize=12,
            titleFontSize=13,
        )
        .configure_legend(
            labelColor="#E2E8F0",
            titleColor="#F8FAFC",
            labelFontSize=12,
            titleFontSize=13,
        )
    )
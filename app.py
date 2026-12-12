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


@st.cache_resource
def get_managers() -> tuple[EmployeeManager, ProjectManager, ReviewManager, AnalyticsManager]:
    """Instantiate DAL managers backed by the Singleton DatabaseConnection."""
    return (
        EmployeeManager(),
        ProjectManager(),
        ReviewManager(),
        AnalyticsManager(),
    )


@st.cache_data(ttl=300)
def _cached_departments(_emp_mgr: EmployeeManager) -> list[dict[str, Any]]:
    return _emp_mgr.get_departments()


@st.cache_data(ttl=300)
def _cached_job_roles(_emp_mgr: EmployeeManager) -> list[str]:
    return _emp_mgr.get_job_roles()


@st.cache_data(ttl=300)
def _cached_dept_analytics(
    _analytics_mgr: AnalyticsManager, selected_dept: str
) -> tuple[dict[str, Any], Any, Any, Any]:
    return (
        _analytics_mgr.get_kpi_summary(selected_dept),
        _analytics_mgr.get_yoy_performance_trends(selected_dept),
        _analytics_mgr.get_attrition_risk_analysis(selected_dept),
        _analytics_mgr.get_project_bottleneck_analysis(selected_dept),
    )


@st.cache_data(ttl=300)
def _cached_top_performers(
    _analytics_mgr: AnalyticsManager, selected_dept: str, top_n: int
) -> Any:
    return _analytics_mgr.get_top_performers_by_department(selected_dept, top_n=top_n)


@st.cache_data(ttl=120)
def _cached_employees_with_history(_emp_mgr: EmployeeManager, limit: int = 30) -> list[dict[str, Any]]:
    return _emp_mgr.get_employees_with_history(limit=limit)


@st.cache_data(ttl=120)
def _cached_search_employees(
    _emp_mgr: EmployeeManager, search_term: str, limit: int = 25
) -> list[dict[str, Any]]:
    return _emp_mgr.search_employees(search_term, limit=limit)


@st.cache_data(ttl=120)
def _cached_projects(_proj_mgr: ProjectManager) -> list[dict[str, Any]]:
    return _proj_mgr.get_projects()


@st.cache_data(ttl=120)
def _cached_next_emp_code(_emp_mgr: EmployeeManager) -> str:
    return _emp_mgr.generate_next_emp_code()


@st.cache_data(ttl=120)
def _cached_next_project_code(_proj_mgr: ProjectManager) -> str:
    return _proj_mgr.generate_next_project_code()


def check_dw_ready(db: DatabaseConnection) -> tuple[bool, str]:
    """Verify MySQL connectivity and presence of hr_dw tables."""
    if st.session_state.get("_dw_ready"):
        return True, "Connected to MySQL (hr_oltp & hr_dw)"
    try:
        row = db.fetch_one(
            """
            SELECT COUNT(*) AS cnt
            FROM information_schema.tables
            WHERE table_schema = 'hr_dw' AND table_name = 'Fact_PerformanceReviews'
            """
        )
        if not row or int(row["cnt"]) == 0:
            return False, "Schemas not initialized yet. Run `python data/synthesizer.py` first."
        st.session_state["_dw_ready"] = True
        return True, "Connected to MySQL (hr_oltp & hr_dw)"
    except Exception as exc:
        return False, str(exc)


def render_connection_sidebar(db: DatabaseConnection) -> bool:
    """Render compact sidebar navigation and MySQL connection status."""
    st.sidebar.title("HR Data Warehouse")
    is_ready, status_msg = check_dw_ready(db)

    if is_ready:
        st.sidebar.success(status_msg)
    else:
        st.sidebar.error(status_msg)

    cfg = DatabaseConnection._load_config()
    with st.sidebar.expander("MySQL Connection Settings", expanded=not is_ready):
        host = st.text_input("Host", value=str(cfg.get("host", "localhost")))
        port = st.number_input("Port", value=int(cfg.get("port", 3306)), step=1)
        user = st.text_input("User", value=str(cfg.get("user", "root")))
        password = st.text_input("Password", type="password", value="")
        if st.button("Reconnect MySQL"):
            st.session_state.pop("_dw_ready", None)
            st.cache_data.clear()
            DatabaseConnection.configure(
                host=host, port=int(port), user=user, password=password
            )
            st.rerun()

    return is_ready


def render_analytics_dashboard(
    emp_mgr: EmployeeManager, analytics_mgr: AnalyticsManager
) -> None:
    """Render OLAP Star Schema executive dashboards."""
    st.header("Executive Analytics Dashboard (OLAP Star Schema)")

    depts = ["All"] + [d["department_name"] for d in _cached_departments(emp_mgr)]
    col_f1, col_f2 = st.columns([1, 3])
    with col_f1:
        selected_dept = _as_str(st.selectbox("Filter by Department", depts), "All")
    with col_f2:
        st.write("")
        top_n = st.slider("Top N Performers per Department", min_value=3, max_value=15, value=5)

    kpis, yoy_df, attr_df, proj_df = _cached_dept_analytics(analytics_mgr, selected_dept)
    top_df = _cached_top_performers(analytics_mgr, selected_dept, top_n)
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Current Employees", f"{kpis['total_employees']:,}")
    k2.metric("Fact Reviews Analyzed", f"{kpis['total_reviews']:,}")
    k3.metric("Avg Performance Score", f"{kpis['avg_performance_score']:.2f} / 5.00")
    k4.metric("Attrition Rate", f"{kpis['attrition_rate']:.2f}%")

    st.caption(
        f"SCD Type 2 Historical Versions Tracked in Dim_Employee: "
        f"{kpis['scd_historical_versions']:,} | "
        f"Avg Monthly Income: ${kpis['avg_monthly_income']:,.2f}"
    )

    st.divider()

    # 1. Year-over-Year Performance Trends
    st.subheader("1. Year-over-Year Performance Trends")
    if not yoy_df.empty:
        yoy_df["year_str"] = yoy_df["year"].astype(str)
        yoy_chart = style_dark_chart(
            alt.Chart(yoy_df)
            .mark_line(point=alt.OverlayMarkDef(size=70), strokeWidth=3)
            .encode(
                x=alt.X("year_str:O", title="Review Year", axis=alt.Axis(labelAngle=0)),
                y=alt.Y(
                    "avg_performance_score:Q",
                    title="Avg Performance Score",
                    scale=alt.Scale(zero=False),
                ),
                color=alt.Color(
                    "department_name:N",
                    title="Department",
                    scale=alt.Scale(range=DEPT_PALETTE),
                ),
                tooltip=[
                    "year",
                    "department_name",
                    "avg_performance_score",
                    "yoy_change",
                    "total_reviews",
                ],
            )
            .properties(height=320)
        )
        st.altair_chart(yoy_chart, theme=None, use_container_width=True)
        with st.expander("View YoY Trend Table (CTE + LAG)"):
            st.dataframe(yoy_df.drop(columns=["year_str"]), use_container_width=True, hide_index=True)
    else:
        st.info("No review trend data available.")

    st.divider()

    # 2. Top-Performing Employees by Department (DENSE_RANK)
    st.subheader("2. Top-Performing Employees by Department (SQL DENSE_RANK)")
    if not top_df.empty:
        top_chart = style_dark_chart(
            alt.Chart(top_df)
            .mark_bar(cornerRadiusEnd=4)
            .encode(
                x=alt.X("avg_score:Q", title="Avg Performance Score", scale=alt.Scale(domain=[0, 5])),
                y=alt.Y("full_name:N", sort="-x", title="Employee"),
                color=alt.Color(
                    "department_name:N",
                    title="Department",
                    scale=alt.Scale(range=DEPT_PALETTE),
                ),
                tooltip=[
                    "dept_rank",
                    "emp_code",
                    "full_name",
                    "department_name",
                    "job_role",
                    "avg_score",
                    "review_count",
                ],
            )
            .properties(height=340)
        )
        st.altair_chart(top_chart, theme=None, use_container_width=True)
        st.dataframe(top_df, use_container_width=True, hide_index=True)
    else:
        st.info("No top-performer records found.")

    st.divider()

    # 3. Attrition Risk & Project Bottleneck Analysis
    col_left, col_right = st.columns(2)

    with col_left:
        st.subheader("3a. Attrition Risk Analysis")
        if not attr_df.empty:
            attr_chart = style_dark_chart(
                alt.Chart(attr_df)
                .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
                .encode(
                    x=alt.X("department_name:N", title="Department", axis=alt.Axis(labelAngle=-15)),
                    y=alt.Y("attrition_rate_pct:Q", title="Attrition Rate (%)"),
                    color=alt.Color(
                        "overtime:N",
                        title="Overtime",
                        scale=alt.Scale(domain=["No", "Yes"], range=OVERTIME_PALETTE),
                    ),
                    xOffset="overtime:N",
                    tooltip=[
                        "department_name",
                        "overtime",
                        "headcount",
                        "attrition_count",
                        "attrition_rate_pct",
                        "avg_job_satisfaction",
                    ],
                )
                .properties(height=310)
            )
            st.altair_chart(attr_chart, theme=None, use_container_width=True)
            st.dataframe(attr_df, use_container_width=True, hide_index=True)

    with col_right:
        st.subheader("3b. Project Bottleneck Analysis")
        if not proj_df.empty:
            proj_chart = style_dark_chart(
                alt.Chart(proj_df)
                .mark_circle(size=160, opacity=0.9)
                .encode(
                    x=alt.X(
                        "avg_allocation_pct:Q",
                        title="Avg Allocation (%)",
                        scale=alt.Scale(zero=False),
                    ),
                    y=alt.Y(
                        "avg_performance_score:Q",
                        title="Avg Performance Score",
                        scale=alt.Scale(zero=False),
                    ),
                    color=alt.Color(
                        "status:N",
                        title="Project Status",
                        scale=alt.Scale(
                            domain=["Active", "Completed", "Delayed", "On Hold"],
                            range=STATUS_PALETTE,
                        ),
                    ),
                    tooltip=[
                        "project_code",
                        "project_name",
                        "status",
                        "staff_count",
                        "avg_allocation_pct",
                        "avg_performance_score",
                        "avg_work_life_balance",
                    ],
                )
                .properties(height=310)
            )
            st.altair_chart(proj_chart, theme=None, use_container_width=True)
            st.dataframe(proj_df, use_container_width=True, hide_index=True)


def render_hr_operations(
    emp_mgr: EmployeeManager, proj_mgr: ProjectManager, rev_mgr: ReviewManager
) -> None:
    """Render OLTP forms and SCD Type 2 management."""
    st.header("HR Operations & SCD Type 2 Management")

    depts = _cached_departments(emp_mgr)
    dept_name_to_id = {d["department_name"]: d["department_id"] for d in depts}
    dept_names = list(dept_name_to_id.keys())
    roles = _cached_job_roles(emp_mgr)

    tab_scd2, tab_onboard, tab_project, tab_review = st.tabs(
        [
            "Update Employee (SCD Type 2)",
            "Onboard Employee",
            "Projects & Assignments",
            "Submit Performance Review",
        ]
    )

    # Tab 1: Update employee attributes -> runs sp_update_employee_scd2 and shows Dim_Employee timeline
    with tab_scd2:
        st.subheader("Update Department / Role / Salary (Triggers SCD Type 2)")
        st.caption(
            "Updating Department, Job Role, Job Level, Salary, or Attrition expires the current "
            "Dim_Employee row (is_current = 0) and inserts a new active version (is_current = 1)."
        )

        col_s1, col_s2 = st.columns([2, 1])
        with col_s1:
            search_q = st.text_input(
                "Search Employee by Code, Name, or Email",
                placeholder="e.g. EMP00001 or John",
            )
        with col_s2:
            show_hist_only = st.checkbox("Show sample employees with SCD2 history", value=True)

        # Query only top 25 matches on demand so we never load all 26,000 rows into a dropdown
        selected_emp_id: int | None = None
        if search_q.strip():
            matches = _cached_search_employees(emp_mgr, search_q.strip(), limit=25)
            if matches:
                emp_options = {
                    f"{m['emp_code']} - {m['full_name']} ({m['department_name']}, {m['job_role']})": m["employee_id"]
                    for m in matches
                }
                chosen_label = _as_str(st.selectbox("Matching Employees", list(emp_options.keys())))
                selected_emp_id = emp_options[chosen_label]
            else:
                st.warning("No matching employees found.")
        elif show_hist_only:
            hist_list = _cached_employees_with_history(emp_mgr, limit=30)
            if hist_list:
                emp_options = {
                    f"{h['emp_code']} - {h['full_name']} ({h['version_count']} SCD2 versions)": h["employee_id"]
                    for h in hist_list
                }
                chosen_label = _as_str(
                    st.selectbox("Employees with Existing SCD Type 2 History", list(emp_options.keys()))
                )
                selected_emp_id = emp_options[chosen_label]
        else:
            recent = _cached_search_employees(emp_mgr, "", limit=25)
            if recent:
                emp_options = {
                    f"{m['emp_code']} - {m['full_name']} ({m['department_name']})": m["employee_id"]
                    for m in recent
                }
                chosen_label = _as_str(st.selectbox("Recent Employees", list(emp_options.keys())))
                selected_emp_id = emp_options[chosen_label]
# Enterprise Employee Analytics & Data Warehouse System

End-to-end HR Analytics & Data Warehousing application built with **Python (OOP)**, **MySQL 8.0 (OLTP + OLAP Star Schema + SCD Type 2)**, **Draw.io**, and **Streamlit**.

## Project Structure

```text
├── app.py                              # Dark-themed Streamlit UI (OLAP Dashboard & HR/SCD2 Forms)
├── requirements.txt
├── .env.example
├── .streamlit/
│   ├── config.toml                     # Streamlit dark theme
│   └── secrets.toml.example            # Template for Streamlit Community Cloud Secrets
├── data/
│   ├── WA_Fn-UseC_-HR-Employee-Attrition.csv
│   └── synthesizer.py                  # Scales base CSV to 100k+ rows with SCD Type 2 history
├── diagrams/
│   ├── oltp_er_diagram.drawio          # Editable OLTP ER Diagram
│   └── olap_star_schema.drawio         # Editable OLAP Star Schema Diagram
├── docs/
│   └── Project_Overview_Brief.docx     # Technical overview document
├── sql/
│   ├── 01_ddl_schemas.sql              # Staging, OLTP (3NF), and OLAP Star Schema DDL
│   ├── 02_etl_staging_to_dw.sql        # CTE & Window Function ETL + SCD Type 2 timeline build
│   ├── 03_stored_procedures.sql        # Transactional OLTP -> OLAP & SCD Type 2 procedures
│   └── 04_analytical_queries.sql       # YoY Trends, DENSE_RANK() Top Performers, Attrition & Bottlenecks
└── src/
    ├── __init__.py
    ├── db_manager.py                   # Thread-safe Singleton DatabaseConnection + MySQLConnectionPool
    ├── models.py                       # Employee, Project, and Review domain entities
    └── managers.py                     # DAL manager classes inheriting DatabaseConnection
```

## Setup (Local or Cloud MySQL / Railway)

1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```
2. **Configure MySQL credentials:**
   Copy `.env.example` to `.env` and set `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, and `MYSQL_PASSWORD` (pointing either to local MySQL 8.0 or your Railway MySQL public TCP proxy).
3. **Synthesize 100,000+ rows & load Staging -> OLTP -> OLAP:**
   ```bash
   python data/synthesizer.py
   ```
   *(You can also inspect or run `sql/01_ddl_schemas.sql`, `sql/02_etl_staging_to_dw.sql`, and `sql/03_stored_procedures.sql` directly in MySQL Workbench.)*
4. **Launch Streamlit locally:**
   ```bash
   streamlit run app.py
   ```

## Streamlit Community Cloud Deployment

1. Push the repository to GitHub (via feature branches merged into `main`).
2. Load schemas and data into a hosted MySQL 8.0 instance (e.g., Railway) using `python data/synthesizer.py`.
3. Create a new app on [share.streamlit.io](https://share.streamlit.io) pointing to `main` and `app.py`, and add the `[mysql]` block from `.streamlit/secrets.toml.example` under **App Settings -> Secrets**.

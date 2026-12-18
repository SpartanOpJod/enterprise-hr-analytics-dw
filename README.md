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

## Railway + Streamlit Community Cloud Deployment

### 1. Create the Railway MySQL database

1. Sign in to [Railway](https://railway.app/) and create a new project.
2. Add the **MySQL** service.
3. Open the MySQL service and find the connection details.
4. Use the **public TCP** host and port for a local setup or external application. The
   public host and port are usually different from the private/internal values.
5. Record:
   - `MYSQL_HOST`
   - `MYSQL_PORT`
   - `MYSQL_USER`
   - `MYSQL_PASSWORD`

Railway may show the database values as a single `MYSQL_URL`. This project uses the
individual MySQL fields shown in `.env.example` instead.

### 2. Initialize and populate Railway MySQL

From the local project directory, copy `.env.example` to `.env` and replace the values
with the Railway public connection details:

```dotenv
MYSQL_HOST=public-host-from-railway
MYSQL_PORT=12345
MYSQL_USER=root
MYSQL_PASSWORD=your_railway_mysql_password
MYSQL_OLTP_DB=hr_oltp
MYSQL_DW_DB=hr_dw
MYSQL_STAGING_DB=hr_staging
```

Then run:

```bash
python -m pip install -r requirements.txt
python data/synthesizer.py
```

The synthesizer creates the staging, HR operations, and analytics schemas and loads the
sample data. It can take several minutes. If Railway rejects the external connection,
verify that the public TCP port is enabled and that the host/port belong to the public
connection section rather than the private Railway network values.

The database can also be initialized from a machine that has MySQL access by running the
same synthesizer; a Railway shell is optional.

### 3. Deploy the Streamlit app

1. Push the repository to GitHub.
2. Open [Streamlit Community Cloud](https://share.streamlit.io/) and sign in with GitHub.
3. Select **Create app**.
4. Choose the forked repository and `main` branch.
5. Set the main file path to `app.py`.
6. Before deploying, open **App settings -> Secrets** and add this TOML:

```toml
[mysql]
host = "public-host-from-railway"
port = 12345
user = "root"
password = "your_railway_mysql_password"
oltp_database = "hr_oltp"
dw_database = "hr_dw"
staging_database = "hr_staging"
```

Use the exact Railway public values. Do not copy `.env` or real credentials into GitHub.
The repository includes `.streamlit/secrets.toml.example` as a template; it is not used
automatically by Streamlit.

### 4. Verify the deployment

1. Deploy or reboot the Streamlit app.
2. Open the application URL.
3. Sign in with:
   - Admin: `admin` / `admin123`
   - HR Operations: `hr` / `hr123`
   - Viewer: `analyst` / `analyst123`
4. Confirm that the HR Analytics Dashboard loads.
5. Sign in as Admin or HR Operations and confirm that Employee & HR Operations is available.
6. Sign in as Viewer and confirm that write actions are hidden and read-only access is shown.

The built-in credentials are demo access for this project. They are not suitable for real
production security. Before using real employee data, replace this demo authentication
with an authenticated identity provider or another production-grade RBAC system.

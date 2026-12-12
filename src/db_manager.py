"""Database connection manager using the Singleton pattern + connection pooling.

Design notes:
- `_instances` stores one instance per class (DatabaseConnection and its Manager subclasses)
  while sharing a single MySQLConnectionPool (`_pool`) across all of them.
- Using a pool instead of one raw connection avoids socket/SSL collisions across Streamlit threads.
"""

from __future__ import annotations

from contextlib import contextmanager
from decimal import Decimal
import os
import re
import threading
import time
from pathlib import Path
from typing import Any, Iterator

from mysql.connector import Error as MySQLError
from mysql.connector.pooling import MySQLConnectionPool, PooledMySQLConnection
import pandas as pd
from dotenv import load_dotenv

load_dotenv()

_TRANSIENT_ERRNOS = {2002, 2003, 2006, 2013, 2055}


class DatabaseConnection:
    """Singleton database connection manager backed by a thread-safe MySQL pool."""

    _instances: dict[type, "DatabaseConnection"] = {}
    _lock = threading.RLock()
    _pool: MySQLConnectionPool | None = None
    _config: dict[str, Any] | None = None

    def __new__(cls, *args: Any, **kwargs: Any) -> "DatabaseConnection":
        # Per-class Singleton: each Manager subclass gets its own instance, all sharing _pool
        with cls._lock:
            if cls not in cls._instances:
                cls._instances[cls] = super().__new__(cls)
            return cls._instances[cls]

    def __init__(self, database: str | None = None) -> None:
        if getattr(self, "_initialized", False):
            return
        self._default_db = database
        self._initialized = True

    @classmethod
    def _load_config(cls) -> dict[str, Any]:
        """Load MySQL configuration from Streamlit secrets (if present) or env vars."""
        if DatabaseConnection._config is not None:
            return DatabaseConnection._config

        cfg: dict[str, Any] = {}
        try:
            import streamlit as st

            if "mysql" in st.secrets:
                sec = st.secrets["mysql"]
                cfg = {
                    "host": sec.get("host", "localhost"),
                    "port": int(sec.get("port", 3306)),
                    "user": sec.get("user", "root"),
                    "password": sec.get("password", ""),
                    "oltp_database": sec.get("oltp_database", "hr_oltp"),
                    "dw_database": sec.get("dw_database", "hr_dw"),
                    "staging_database": sec.get("staging_database", "hr_staging"),
                }
        except Exception:
            cfg = {}

        if not cfg:
            cfg = {
                "host": os.getenv("MYSQL_HOST", "localhost"),
                "port": int(os.getenv("MYSQL_PORT", "3306")),
                "user": os.getenv("MYSQL_USER", "root"),
                "password": os.getenv("MYSQL_PASSWORD", ""),
                "oltp_database": os.getenv("MYSQL_OLTP_DB", "hr_oltp"),
                "dw_database": os.getenv("MYSQL_DW_DB", "hr_dw"),
                "staging_database": os.getenv("MYSQL_STAGING_DB", "hr_staging"),
            }

        DatabaseConnection._config = cfg
        return DatabaseConnection._config

    @classmethod
    def configure(
        cls,
        host: str = "localhost",
        port: int = 3306,
        user: str = "root",
        password: str = "",
        oltp_database: str = "hr_oltp",
        dw_database: str = "hr_dw",
        staging_database: str = "hr_staging",
    ) -> None:
        """Override connection settings programmatically and reset the pool."""
        with DatabaseConnection._lock:
            DatabaseConnection.close_connection()
            DatabaseConnection._config = {
                "host": host,
                "port": int(port),
                "user": user,
                "password": password,
                "oltp_database": oltp_database,
                "dw_database": dw_database,
                "staging_database": staging_database,
            }

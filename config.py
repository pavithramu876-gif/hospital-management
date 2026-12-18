import os
import sqlite3
import mysql.connector

SQLITE_PATH = os.path.join(os.path.dirname(__file__), "database", "hospital.db")


from datetime import date, datetime, time, timedelta
from decimal import Decimal

# Register SQLite adapters for Python datetime/date/time objects
def _adapt_time(t):
    return t.strftime("%H:%M:%S")

def _adapt_date(d):
    return d.isoformat()

def _adapt_datetime(dt):
    return dt.strftime("%Y-%m-%d %H:%M:%S")

sqlite3.register_adapter(time, _adapt_time)
sqlite3.register_adapter(date, _adapt_date)
sqlite3.register_adapter(datetime, _adapt_datetime)
sqlite3.register_adapter(Decimal, float)

def _convert_param(p):
    """Normalize parameters for SQLite execution."""
    if isinstance(p, time):
        return p.strftime("%H:%M:%S")
    if isinstance(p, timedelta):
        total_sec = int(p.total_seconds())
        h = total_sec // 3600
        m = (total_sec % 3600) // 60
        s = total_sec % 60
        return f"{h:02d}:{m:02d}:{s:02d}"
    if isinstance(p, datetime):
        return p.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(p, date):
        return p.isoformat()
    if isinstance(p, Decimal):
        return float(p)
    if isinstance(p, str) and len(p) == 5 and p[2] == ":" and p[:2].isdigit() and p[3:].isdigit():
        return p + ":00"
    return p


class SQLiteDictCursor:
    def __init__(self, cursor):
        self._cursor = cursor
        self.lastrowid = None
        self.rowcount = 0

    def execute(self, sql, params=()):
        # Replace MySQL %s with SQLite ? placeholder
        # and CURDATE() with date('now')
        converted_sql = sql.replace("%s", "?")
        converted_sql = converted_sql.replace("CURDATE()", "date('now')")
        converted_sql = converted_sql.replace("FOR UPDATE", "")

        if isinstance(params, (list, tuple)):
            converted_params = tuple(_convert_param(p) for p in params)
        elif isinstance(params, dict):
            converted_params = {k: _convert_param(v) for k, v in params.items()}
        else:
            converted_params = _convert_param(params)

        self._cursor.execute(converted_sql, converted_params)
        self.lastrowid = self._cursor.lastrowid
        self.rowcount = self._cursor.rowcount
        return self

    def fetchone(self):
        row = self._cursor.fetchone()
        if not row:
            return None
        columns = [desc[0] for desc in self._cursor.description]
        return dict(zip(columns, row))

    def fetchall(self):
        rows = self._cursor.fetchall()
        if not rows:
            return []
        columns = [desc[0] for desc in self._cursor.description]
        return [dict(zip(columns, row)) for row in rows]

    def close(self):
        self._cursor.close()


class SQLiteConnectionWrapper:
    def __init__(self, conn):
        self._conn = conn

    def cursor(self, dictionary=True):
        return SQLiteDictCursor(self._conn.cursor())

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        self._conn.close()

    def is_connected(self):
        return True


def get_db_connection():
    """
    Attempts to connect to MySQL database first.
    If MySQL connection is not configured yet, seamlessly falls back
    to the local SQLite database so all hospital modules function out-of-the-box.
    """
    db_password = os.getenv("DB_PASSWORD", "ChooseYourOwnStrongPassword123!")

    # 1. Try MySQL Connection
    try:
        mysql_conn = mysql.connector.connect(
            host=os.getenv("DB_HOST", "localhost"),
            port=int(os.getenv("DB_PORT", "3306")),
            user=os.getenv("DB_USER", "hospital_app"),
            password=db_password,
            database=os.getenv("DB_NAME", "hospital_db"),
            autocommit=False
        )
        if mysql_conn.is_connected():
            return mysql_conn
    except Exception:
        pass

    # 2. Fallback to Local SQLite DB
    if not os.path.exists(SQLITE_PATH):
        from init_local_db import init_local_sqlite
        init_local_sqlite()

    sqlite_conn = sqlite3.connect(SQLITE_PATH)
    return SQLiteConnectionWrapper(sqlite_conn)

import os
import sys
import mysql.connector
from mysql.connector import errorcode

SQL_FILE_PATH = os.path.join(os.path.dirname(__file__), "database", "hospital_db.sql")


def run_setup(root_password=""):
    print("=" * 60)
    print("CarePoint Hospital Management System — Database Setup")
    print("=" * 60)

    # 1. Connect to MySQL Server (default as root or specified user)
    db_user = os.getenv("DB_ADMIN_USER", "root")
    db_password = root_password or os.getenv("MYSQL_ROOT_PASSWORD", os.getenv("DB_PASSWORD", ""))
    db_host = os.getenv("DB_HOST", "localhost")
    db_port = int(os.getenv("DB_PORT", "3306"))

    print(f"Connecting to MySQL server at {db_host}:{db_port} as '{db_user}'...")

    try:
        conn = mysql.connector.connect(
            host=db_host,
            port=db_port,
            user=db_user,
            password=db_password
        )
        print("Connected to MySQL server successfully!")
    except mysql.connector.Error as err:
        print(f"\n[ERROR] Could not connect to MySQL server: {err}")
        print("\nPlease verify:")
        print("1. MySQL service 'MySQL2610' is running.")
        print("2. The root password entered is correct.")
        return False

    cursor = conn.cursor()

    try:
        # 2. Create dedicated application user if connecting as root
        if db_user == "root":
            app_user_pass = os.getenv("DB_PASSWORD", "ChooseYourOwnStrongPassword123!")
            print(f"Configuring application user 'hospital_app'@'localhost'...")
            try:
                cursor.execute(
                    f"CREATE USER IF NOT EXISTS 'hospital_app'@'localhost' IDENTIFIED BY '{app_user_pass}';"
                )
                cursor.execute(
                    f"ALTER USER 'hospital_app'@'localhost' IDENTIFIED BY '{app_user_pass}';"
                )
                cursor.execute(
                    "GRANT ALL PRIVILEGES ON hospital_db.* TO 'hospital_app'@'localhost';"
                )
                cursor.execute("FLUSH PRIVILEGES;")
                print("Application user 'hospital_app' configured with full permissions.")
            except Exception as e:
                print(f"Note on user setup: {e}")

        # 3. Read and execute hospital_db.sql
        print(f"Reading schema from: {SQL_FILE_PATH}")
        with open(SQL_FILE_PATH, "r", encoding="utf-8") as f:
            sql_script = f.read()

        statements = [stmt.strip() for stmt in sql_script.split(";") if stmt.strip()]

        print(f"Executing {len(statements)} SQL statements...")
        for stmt in statements:
            # Skip empty or comment-only statements
            cleaned = "\n".join([line for line in stmt.splitlines() if not line.strip().startswith("--")])
            if cleaned.strip():
                cursor.execute(stmt)

        conn.commit()
        print("All tables and initial sample data inserted successfully!")

        # 4. Verification
        cursor.execute("USE hospital_db;")
        cursor.execute("SHOW TABLES;")
        tables = [t[0] for t in cursor.fetchall()]
        print(f"\nVerified tables in 'hospital_db': {', '.join(tables)}")

        print("\nSetup Complete! You can now run 'python app.py' to launch the hospital system.")
        return True

    except Exception as e:
        print(f"\n[ERROR] Failed to execute setup: {e}")
        return False
    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    pwd = sys.argv[1] if len(sys.argv) > 1 else ""
    if not pwd and not os.getenv("MYSQL_ROOT_PASSWORD") and not os.getenv("DB_PASSWORD"):
        import getpass
        try:
            pwd = getpass.getpass("Enter MySQL root password (leave blank to try empty): ")
        except Exception:
            pwd = ""
    run_setup(pwd)

from config import get_db_connection

try:
    connection = get_db_connection()

    if connection.is_connected():
        cursor = connection.cursor(dictionary=True)
        # Determine engine
        is_mysql = hasattr(connection, "cmd_query") or "mysql" in str(type(connection)).lower()

        if is_mysql:
            cursor.execute("SELECT DATABASE()")
            db_name = cursor.fetchone()["DATABASE()"]
            print("MySQL connection successful!")
            print("Connected database:", db_name)
            cursor.execute("SHOW TABLES")
            tables = [list(row.values())[0] for row in cursor.fetchall()]
        else:
            print("Database connection successful! (Active Engine: SQLite Local Fallback)")
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")
            tables = [row["name"] for row in cursor.fetchall()]

        print("Existing tables:", tables)
        cursor.close()

    connection.close()

except Exception as error:
    print("Database connection failed.")
    print("Error:", error)

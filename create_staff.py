from getpass import getpass
from werkzeug.security import generate_password_hash
from config import get_db_connection


def main():
    print("=" * 50)
    print("CarePoint Hospital — Create Staff Account")
    print("=" * 50)

    name = input("Enter staff full name: ").strip()
    email = input("Enter staff email: ").strip().lower()
    role = input("Enter role (admin/doctor): ").strip().lower()

    if not name or not email or role not in ("admin", "doctor"):
        print("Invalid name, email, or role.")
        return

    password = getpass("Enter a password of at least 8 characters: ")
    if len(password) < 8:
        print("Password must contain at least 8 characters.")
        return

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute(
            """
            INSERT INTO users (full_name, email, password_hash, role)
            VALUES (%s, %s, %s, %s)
            """,
            (name, email, generate_password_hash(password), role)
        )
        user_id = cursor.lastrowid
        conn.commit()
        print(f"\nUser account for {name} ({role}) created successfully with User ID #{user_id}.")

        if role == "doctor":
            print("\nSetting up Doctor Profile...")
            cursor.execute("SELECT department_id, department_name FROM departments ORDER BY department_name")
            departments = cursor.fetchall()

            if not departments:
                print("No departments found. Creating default 'General Medicine' department...")
                cursor.execute("INSERT INTO departments (department_name) VALUES ('General Medicine')")
                conn.commit()
                dept_id = cursor.lastrowid
            else:
                print("Available Departments:")
                for d in departments:
                    print(f"  [{d['department_id']}] {d['department_name']}")
                dept_id_input = input("Enter Department ID (or press Enter for first one): ").strip()
                dept_id = int(dept_id_input) if dept_id_input.isdigit() else departments[0]['department_id']

            qualification = input("Enter qualification (e.g., MBBS, MD): ").strip() or "MBBS, MD"
            fee_input = input("Enter consultation fee (default 500.00): ").strip()
            fee = float(fee_input) if fee_input else 500.00
            exp_input = input("Enter years of experience (default 5): ").strip()
            experience = int(exp_input) if exp_input.isdigit() else 5
            bio = input("Enter short bio: ").strip() or "Consultant specialist"

            cursor.execute(
                """
                INSERT INTO doctors (user_id, department_id, qualification, consultation_fee, experience_years, bio)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (user_id, dept_id, qualification, fee, experience, bio)
            )
            doctor_id = cursor.lastrowid

            # Add default availability slot for today
            cursor.execute(
                """
                INSERT INTO doctor_availability (doctor_id, available_date, start_time, end_time, slot_duration_mins)
                VALUES (%s, CURDATE(), '09:00:00', '17:00:00', 15)
                """,
                (doctor_id,)
            )
            conn.commit()
            print(f"Doctor profile created successfully (Doctor ID #{doctor_id}) with standard availability slot!")

    except Exception as error:
        conn.rollback()
        print(f"Account creation failed: {error}")
    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    main()

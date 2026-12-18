"""
Database Schema Migration & Data Integrity Helper
Safely upgrades existing SQLite/MySQL databases without breaking existing data.
"""

import secrets
from datetime import date, timedelta
from config import get_db_connection


def _is_mysql_conn(conn) -> bool:
    return hasattr(conn, "cmd_query") or "mysql" in str(type(conn)).lower()


def _get_existing_columns(cursor, table_name: str, is_mysql: bool) -> set[str]:
    if is_mysql:
        cursor.execute(f"SHOW COLUMNS FROM {table_name}")
        return {row["Field"] for row in cursor.fetchall()}
    cursor.execute(f"PRAGMA table_info({table_name})")
    return {row["name"] for row in cursor.fetchall()}


def _add_column_if_missing(cursor, table: str, col: str, sqlite_def: str, mysql_def: str, is_mysql: bool, existing: set[str]):
    if col in existing:
        return
    col_def = mysql_def if is_mysql else sqlite_def
    cursor.execute(f"ALTER TABLE {table} ADD COLUMN {col} {col_def}")
    existing.add(col)


def generate_qr_token(appointment_id: int) -> str:
    return f"CP-{int(appointment_id):04d}-{secrets.token_hex(4).upper()}"


def ensure_schema_and_seed():
    """Ensure all Patient Portal tables, columns, and valid operational seed data exist."""
    conn = get_db_connection()
    is_mysql = _is_mysql_conn(conn)
    cursor = conn.cursor(dictionary=True)

    try:
        # 1. Extend `users` table with Patient Profile columns
        user_cols = _get_existing_columns(cursor, "users", is_mysql)
        _add_column_if_missing(cursor, "users", "date_of_birth", "DATE", "DATE DEFAULT NULL", is_mysql, user_cols)
        _add_column_if_missing(cursor, "users", "gender", "TEXT", "VARCHAR(20) DEFAULT NULL", is_mysql, user_cols)
        _add_column_if_missing(cursor, "users", "blood_group", "TEXT", "VARCHAR(10) DEFAULT NULL", is_mysql, user_cols)
        _add_column_if_missing(cursor, "users", "emergency_contact_name", "TEXT", "VARCHAR(150) DEFAULT NULL", is_mysql, user_cols)
        _add_column_if_missing(cursor, "users", "emergency_contact_phone", "TEXT", "VARCHAR(20) DEFAULT NULL", is_mysql, user_cols)
        _add_column_if_missing(cursor, "users", "address", "TEXT", "TEXT DEFAULT NULL", is_mysql, user_cols)

        # 2. Extend `appointments` table with notes & QR verification columns
        appt_cols = _get_existing_columns(cursor, "appointments", is_mysql)
        _add_column_if_missing(cursor, "appointments", "consultation_notes", "TEXT", "TEXT DEFAULT NULL", is_mysql, appt_cols)
        _add_column_if_missing(cursor, "appointments", "qr_token", "TEXT", "VARCHAR(64) DEFAULT NULL", is_mysql, appt_cols)
        _add_column_if_missing(cursor, "appointments", "checked_in", "INTEGER DEFAULT 0", "TINYINT(1) NOT NULL DEFAULT 0", is_mysql, appt_cols)
        _add_column_if_missing(cursor, "appointments", "checked_in_at", "TIMESTAMP", "DATETIME DEFAULT NULL", is_mysql, appt_cols)
        _add_column_if_missing(cursor, "appointments", "updated_at", "TIMESTAMP", "TIMESTAMP NULL DEFAULT NULL", is_mysql, appt_cols)

        # 3. Create `prescriptions` table if missing (e.g. on MySQL)
        if is_mysql:
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS prescriptions (
                prescription_id INT AUTO_INCREMENT PRIMARY KEY,
                appointment_id INT NOT NULL,
                patient_id INT NOT NULL,
                doctor_id INT NOT NULL,
                medicine_id INT DEFAULT NULL,
                medicine_name VARCHAR(150) NOT NULL,
                quantity INT NOT NULL DEFAULT 1,
                unit_type VARCHAR(50) DEFAULT 'Tablets',
                dosage VARCHAR(150) NOT NULL,
                duration_days INT DEFAULT 5,
                instructions TEXT,
                dispense_status VARCHAR(60) DEFAULT 'Provided / Dispensed',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT fk_presc_appt FOREIGN KEY (appointment_id) REFERENCES appointments(appointment_id) ON DELETE CASCADE,
                CONSTRAINT fk_presc_patient FOREIGN KEY (patient_id) REFERENCES users(user_id) ON DELETE CASCADE,
                CONSTRAINT fk_presc_doctor FOREIGN KEY (doctor_id) REFERENCES doctors(doctor_id) ON DELETE CASCADE
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS medical_records (
                record_id INT AUTO_INCREMENT PRIMARY KEY,
                patient_id INT NOT NULL,
                appointment_id INT DEFAULT NULL,
                doctor_id INT DEFAULT NULL,
                record_type VARCHAR(60) NOT NULL,
                title VARCHAR(200) NOT NULL,
                description TEXT,
                report_date DATE NOT NULL,
                file_name VARCHAR(255) DEFAULT NULL,
                stored_path VARCHAR(255) DEFAULT NULL,
                file_size INT DEFAULT 0,
                mime_type VARCHAR(100) DEFAULT NULL,
                uploaded_by VARCHAR(150) DEFAULT 'CarePoint Clinical Team',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT fk_medrec_patient FOREIGN KEY (patient_id) REFERENCES users(user_id) ON DELETE CASCADE
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS notifications (
                notification_id INT AUTO_INCREMENT PRIMARY KEY,
                user_id INT NOT NULL,
                category VARCHAR(40) NOT NULL,
                title VARCHAR(180) NOT NULL,
                message TEXT NOT NULL,
                link_url VARCHAR(255) DEFAULT NULL,
                is_read TINYINT(1) NOT NULL DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT fk_notif_user FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS patient_feedback (
                feedback_id INT AUTO_INCREMENT PRIMARY KEY,
                patient_id INT NOT NULL,
                appointment_id INT DEFAULT NULL,
                doctor_id INT DEFAULT NULL,
                doctor_rating INT NOT NULL,
                hospital_rating INT NOT NULL,
                comments TEXT NOT NULL,
                would_recommend TINYINT(1) NOT NULL DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT fk_fb_patient FOREIGN KEY (patient_id) REFERENCES users(user_id) ON DELETE CASCADE
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """)
        else:
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS prescriptions (
                prescription_id INTEGER PRIMARY KEY AUTOINCREMENT,
                appointment_id INTEGER NOT NULL,
                patient_id INTEGER NOT NULL,
                doctor_id INTEGER NOT NULL,
                medicine_id INTEGER,
                medicine_name TEXT NOT NULL,
                quantity INTEGER NOT NULL DEFAULT 1,
                unit_type TEXT DEFAULT 'Tablets',
                dosage TEXT NOT NULL,
                duration_days INTEGER DEFAULT 5,
                instructions TEXT DEFAULT 'Take after meals',
                dispense_status TEXT DEFAULT 'Provided / Dispensed',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS medical_records (
                record_id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL,
                appointment_id INTEGER,
                doctor_id INTEGER,
                record_type TEXT NOT NULL,
                title TEXT NOT NULL,
                description TEXT,
                report_date DATE NOT NULL,
                file_name TEXT,
                stored_path TEXT,
                file_size INTEGER DEFAULT 0,
                mime_type TEXT,
                uploaded_by TEXT DEFAULT 'CarePoint Clinical Team',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (patient_id) REFERENCES users(user_id)
            )
            """)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS notifications (
                notification_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                category TEXT NOT NULL,
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                link_url TEXT,
                is_read INTEGER NOT NULL DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(user_id)
            )
            """)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS patient_feedback (
                feedback_id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL,
                appointment_id INTEGER,
                doctor_id INTEGER,
                doctor_rating INTEGER NOT NULL,
                hospital_rating INTEGER NOT NULL,
                comments TEXT NOT NULL,
                would_recommend INTEGER NOT NULL DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (patient_id) REFERENCES users(user_id)
            )
            """)

        today = date.today()
        today_str = today.isoformat()

        # 4. Ensure every doctor has upcoming availability windows so booking works anytime
        cursor.execute("SELECT doctor_id FROM doctors")
        doctor_rows = cursor.fetchall()
        for drow in doctor_rows:
            did = drow["doctor_id"]
            cursor.execute(
                "SELECT COUNT(*) AS cnt FROM doctor_availability WHERE doctor_id = %s AND available_date >= %s",
                (did, today_str),
            )
            if cursor.fetchone()["cnt"] == 0:
                default_windows = [
                    (did, today_str, "09:00:00", "13:00:00", 15),
                    (did, today_str, "14:00:00", "18:00:00", 15),
                    (did, (today + timedelta(days=1)).isoformat(), "09:00:00", "13:00:00", 15),
                    (did, (today + timedelta(days=2)).isoformat(), "10:00:00", "14:00:00", 15),
                    (did, (today + timedelta(days=3)).isoformat(), "09:00:00", "13:00:00", 15),
                ]
                for w in default_windows:
                    cursor.execute(
                        """
                        INSERT INTO doctor_availability (doctor_id, available_date, start_time, end_time, slot_duration_mins)
                        VALUES (%s, %s, %s, %s, %s)
                        """,
                        w,
                    )

        # 5. Backfill missing appointment reasons
        cursor.execute(
            """
            UPDATE appointments
            SET reason = 'General Consultation & Health Checkup'
            WHERE reason IS NULL OR TRIM(reason) = ''
            """
        )

        # 6. Populate demo patient profile if empty & ensure up-to-date operational sample records
        cursor.execute("SELECT * FROM users WHERE email = 'patient@carepoint.com'")
        demo_patient = cursor.fetchone()
        if demo_patient:
            pid = demo_patient["user_id"]
            if not demo_patient.get("date_of_birth"):
                cursor.execute(
                    """
                    UPDATE users
                    SET date_of_birth = %s,
                        gender = %s,
                        blood_group = %s,
                        emergency_contact_name = %s,
                        emergency_contact_phone = %s,
                        address = %s
                    WHERE user_id = %s
                    """,
                    ("1994-06-14", "Male", "O+", "Sneha Verma", "9876543299", "24 Parkview Enclave, Medical City", pid),
                )

            # Refresh stale pre-seeded demo appointments if all demo appointments are in the past
            cursor.execute(
                "SELECT COUNT(*) AS cnt FROM appointments WHERE patient_id = %s AND appointment_date >= %s AND status IN ('pending', 'confirmed')",
                (pid, today_str),
            )
            has_upcoming_demo = cursor.fetchone()["cnt"] > 0

            if not has_upcoming_demo:
                # Update any stale pending/confirmed seeded appointments from prior months for demo patient
                cursor.execute(
                    "SELECT appointment_id, status FROM appointments WHERE patient_id = %s ORDER BY appointment_id ASC",
                    (pid,),
                )
                existing_appts = cursor.fetchall()
                if existing_appts:
                    # Refresh appointment #1 to upcoming confirmed, and convert stale past pending items into realistic completed/cancelled history
                    first_id = existing_appts[0]["appointment_id"]
                    cursor.execute(
                        """
                        UPDATE appointments
                        SET appointment_date = %s, appointment_time = '10:00:00', status = 'confirmed',
                            reason = 'Cardiac checkup, ECG review, and blood pressure monitoring',
                            consultation_notes = 'Follow-up cardiac evaluation scheduled. Continue prescribed statin therapy.'
                        WHERE appointment_id = %s
                        """,
                        ((today + timedelta(days=1)).isoformat(), first_id),
                    )
                    if len(existing_appts) >= 2:
                        second_id = existing_appts[1]["appointment_id"]
                        cursor.execute(
                            """
                            UPDATE appointments
                            SET appointment_date = %s, appointment_time = '11:00:00', status = 'completed',
                                reason = 'Lipid profile review and hypertension management',
                                consultation_notes = 'BP 126/82 mmHg. LDL trending down. Continue Atorvastatin 20mg nightly and low-sodium diet.'
                            WHERE appointment_id = %s
                            """,
                            ((today - timedelta(days=5)).isoformat(), second_id),
                        )
                        # Align demo prescriptions for patient_id=pid to this completed appointment
                        cursor.execute(
                            "UPDATE prescriptions SET appointment_id = %s WHERE patient_id = %s AND appointment_id NOT IN (SELECT appointment_id FROM appointments WHERE patient_id = %s)",
                            (second_id, pid, pid),
                        )
                    if len(existing_appts) >= 3:
                        third_id = existing_appts[2]["appointment_id"]
                        cursor.execute(
                            """
                            UPDATE appointments
                            SET appointment_date = %s, appointment_time = '12:30:00', status = 'cancelled',
                                reason = 'Seasonal allergy & mild sore throat consultation'
                            WHERE appointment_id = %s
                            """,
                            ((today - timedelta(days=12)).isoformat(), third_id),
                        )

                    # Add one pending appointment today+2 if none pending
                    cursor.execute(
                        "SELECT COUNT(*) AS cnt FROM appointments WHERE patient_id = %s AND status = 'pending' AND appointment_date >= %s",
                        (pid, today_str),
                    )
                    if cursor.fetchone()["cnt"] == 0:
                        cursor.execute(
                            """
                            INSERT INTO appointments (patient_id, doctor_id, appointment_date, appointment_time, reason, status)
                            VALUES (%s, 2, %s, '11:30:00', 'Preventive health screening & seasonal immunization consult', 'pending')
                            """,
                            (pid, (today + timedelta(days=2)).isoformat()),
                        )

            # Ensure demo patient has medical records if empty
            cursor.execute("SELECT COUNT(*) AS cnt FROM medical_records WHERE patient_id = %s", (pid,))
            if cursor.fetchone()["cnt"] == 0:
                cursor.execute(
                    "SELECT appointment_id, doctor_id FROM appointments WHERE patient_id = %s AND status = 'completed' ORDER BY appointment_date DESC LIMIT 1",
                    (pid,),
                )
                comp = cursor.fetchone()
                comp_aid = comp["appointment_id"] if comp else None
                comp_did = comp["doctor_id"] if comp else 1

                seed_records = [
                    (
                        pid, comp_aid, 1, "Lab Report",
                        "Comprehensive Lipid Profile & Fasting Glucose",
                        "Total Cholesterol: 178 mg/dL (Normal <200) | LDL: 98 mg/dL | HDL: 52 mg/dL | Triglycerides: 132 mg/dL | Fasting Blood Glucose: 94 mg/dL. Overall metabolic panel within healthy target range.",
                        (today - timedelta(days=5)).isoformat(),
                        None, None, 0, "application/pdf", "CarePoint Central Diagnostics Lab",
                    ),
                    (
                        pid, comp_aid, comp_did, "Consultation Note",
                        "Cardiology OPD Follow-Up Summary",
                        "Resting vitals stable (HR 72 bpm, BP 126/82 mmHg, SpO2 99%). ECG normal sinus rhythm without ST-T changes. Continue current regimen and recheck lipid panel in 12 weeks.",
                        (today - timedelta(days=5)).isoformat(),
                        None, None, 0, "application/pdf", "Dr. Rajesh Sharma",
                    ),
                    (
                        pid, None, 1, "Lab Report",
                        "Complete Blood Count (CBC) & ECG Baseline",
                        "Hemoglobin: 14.4 g/dL | WBC: 6,800 /uL | Platelets: 245,000 /uL | 12-Lead ECG: Normal sinus rhythm.",
                        (today - timedelta(days=24)).isoformat(),
                        None, None, 0, "application/pdf", "CarePoint Hematology & Cardiac Lab",
                    ),
                ]
                for rec in seed_records:
                    cursor.execute(
                        """
                        INSERT INTO medical_records
                            (patient_id, appointment_id, doctor_id, record_type, title, description, report_date,
                             file_name, stored_path, file_size, mime_type, uploaded_by)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        rec,
                    )

            # Ensure demo patient has notifications if empty
            cursor.execute("SELECT COUNT(*) AS cnt FROM notifications WHERE user_id = %s", (pid,))
            if cursor.fetchone()["cnt"] == 0:
                seed_notifs = [
                    (
                        pid, "confirmation",
                        "Appointment Confirmed with Dr. Rajesh Sharma",
                        f"Your Cardiology consultation for {(today + timedelta(days=1)).strftime('%d %b %Y')} at 10:00 AM is confirmed. Your QR Appointment Pass is ready.",
                        "/patient/appointments", 0,
                    ),
                    (
                        pid, "reminder",
                        "Upcoming Consultation Reminder",
                        "Please arrive 15 minutes early at OPD Reception and carry your digital QR pass or PDF confirmation.",
                        "/patient/appointments", 0,
                    ),
                    (
                        pid, "schedule_change",
                        "Lab Report Uploaded to Medical Records",
                        "Your Comprehensive Lipid Profile & Fasting Glucose report is now available in Medical Records.",
                        "/patient/records", 0,
                    ),
                    (
                        pid, "announcement",
                        "24/7 CarePoint Pharmacy & Preventive Wing",
                        "CarePoint Extended OPD hours run 8:00 AM to 8:00 PM daily. Preventive health check packages are available at Reception.",
                        "/doctors", 1,
                    ),
                ]
                for n in seed_notifs:
                    cursor.execute(
                        """
                        INSERT INTO notifications (user_id, category, title, message, link_url, is_read)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        """,
                        n,
                    )

        # 7. Ensure all confirmed appointments have a unique qr_token
        cursor.execute("SELECT appointment_id FROM appointments WHERE status = 'confirmed' AND (qr_token IS NULL OR qr_token = '')")
        for row in cursor.fetchall():
            cursor.execute(
                "UPDATE appointments SET qr_token = %s WHERE appointment_id = %s",
                (generate_qr_token(row["appointment_id"]), row["appointment_id"]),
            )

        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()

import os
import csv
import io
import re
import uuid
import random
import secrets
from datetime import date, datetime, time, timedelta
from functools import wraps

from flask import (
    Flask, render_template, request, redirect,
    url_for, session, flash, abort, jsonify, Response, send_from_directory
)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

from config import get_db_connection
from ml_engine import predictor
from db_migrations import ensure_schema_and_seed, generate_qr_token
from pdf_utils import generate_appointment_confirmation_pdf, generate_medical_record_pdf

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "carepoint-hospital-secret-dev-key-2026")
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # 5 MB upload limit

UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uploads", "medical_records")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
ALLOWED_RECORD_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".txt", ".csv"}

HOSPITAL_INFO = {
    "name": "CarePoint Hospital & Health System",
    "helpline": "+91 (800) 456-7890",
    "email": "care@carepointhospital.org",
    "address": "402 Health Avenue, Medical City",
    "opd_hours": "8:00 AM – 8:00 PM (Mon–Sun)"
}

# Ensure DB schema upgrades and operational seed data exist on startup
ensure_schema_and_seed()


# ==========================================================
# Formatting & Security Helpers (CSRF, Dates, Doctor Titles)
# ==========================================================
def format_doctor_name(name):
    """Ensure doctor names always display a single 'Dr.' prefix."""
    raw = str(name or "").strip()
    if not raw:
        return "Dr. Specialist"
    cleaned = re.sub(r"^(dr\.?\s+)+", "", raw, flags=re.IGNORECASE).strip()
    return f"Dr. {cleaned}"


def format_date_display(val):
    if not val:
        return "—"
    if isinstance(val, datetime):
        return val.strftime("%d %b %Y")
    if isinstance(val, date):
        return val.strftime("%d %b %Y")
    s = str(val).strip()[:10]
    try:
        return date.fromisoformat(s).strftime("%d %b %Y")
    except ValueError:
        return str(val)


def format_time_display(val):
    if val is None or val == "":
        return "—"
    if isinstance(val, timedelta):
        total_sec = int(val.total_seconds())
        h = (total_sec // 3600) % 24
        m = (total_sec % 3600) // 60
        return datetime.strptime(f"{h:02d}:{m:02d}", "%H:%M").strftime("%I:%M %p")
    if isinstance(val, (datetime, time)):
        return val.strftime("%I:%M %p")
    s = str(val).strip()
    for fmt in ("%H:%M:%S", "%H:%M"):
        try:
            return datetime.strptime(s[:8] if fmt == "%H:%M:%S" else s[:5], fmt).strftime("%I:%M %p")
        except ValueError:
            continue
    return s


def compute_initials(name):
    parts = [p for p in re.sub(r"^(dr\.?\s+)+", "", str(name or "").strip(), flags=re.IGNORECASE).split() if p]
    if not parts:
        return "CP"
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][0] + parts[-1][0]).upper()


def compute_age(dob_val):
    if not dob_val:
        return None
    try:
        dob = dob_val if isinstance(dob_val, date) else date.fromisoformat(str(dob_val)[:10])
        today = date.today()
        return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
    except ValueError:
        return None


app.jinja_env.filters["dr_name"] = format_doctor_name
app.jinja_env.filters["fmt_date"] = format_date_display
app.jinja_env.filters["fmt_time"] = format_time_display
app.jinja_env.filters["initials"] = compute_initials


def get_csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(32)
    return session["csrf_token"]


app.jinja_env.globals["csrf_token"] = get_csrf_token


@app.before_request
def csrf_protect():
    get_csrf_token()
    if request.method in ("POST", "PUT", "DELETE", "PATCH"):
        expected = session.get("csrf_token", "")
        provided = request.form.get("csrf_token") or request.headers.get("X-CSRFToken") or ""
        if not expected or not provided or not secrets.compare_digest(expected, provided):
            if request.is_json or request.path.startswith("/api/"):
                return jsonify({"error": "Invalid or missing CSRF token. Please refresh and try again."}), 403
            flash("Your session form token expired or was invalid. Please try submitting again.", "warning")
            return redirect(request.referrer or url_for("index"))


@app.context_processor
def inject_portal_context():
    unread_count = 0
    recent_notifs = []
    uid = session.get("user_id")
    if uid:
        try:
            row = query_db(
                "SELECT COUNT(*) AS cnt FROM notifications WHERE user_id = %s AND is_read = 0",
                (uid,),
                fetchone=True
            )
            unread_count = row["cnt"] if row else 0
            recent_notifs = query_db(
                """
                SELECT notification_id, category, title, message, link_url, is_read, created_at
                FROM notifications
                WHERE user_id = %s
                ORDER BY created_at DESC, notification_id DESC
                LIMIT 6
                """,
                (uid,)
            )
        except Exception:
            unread_count = 0
            recent_notifs = []

    return {
        "csrf_token": get_csrf_token,
        "hospital_info": HOSPITAL_INFO,
        "unread_notifications_count": unread_count,
        "recent_notifications": recent_notifs,
        "current_date_display": date.today().strftime("%A, %d %b %Y"),
        "today_iso": date.today().isoformat(),
    }


def create_notification(user_id, category, title, message, link_url=None):
    """Persist an in-app notification for a user."""
    try:
        query_db(
            """
            INSERT INTO notifications (user_id, category, title, message, link_url, is_read)
            VALUES (%s, %s, %s, %s, %s, 0)
            """,
            (user_id, category, title, message, link_url),
            commit=True
        )
    except Exception:
        pass


# ==========================================================
# Database Helper
# ==========================================================
def query_db(sql, params=(), fetchone=False, commit=False):
    """Execute SQL query with automatic cursor and connection cleanup."""
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute(sql, params)
        if commit:
            connection.commit()
            return cursor.lastrowid
        result = cursor.fetchone() if fetchone else cursor.fetchall()
        return result
    finally:
        cursor.close()
        connection.close()


# ==========================================================
# Authentication & Role Decorators
# ==========================================================
def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to access this page.", "warning")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def role_required(*roles):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if "user_id" not in session:
                flash("Please log in first.", "warning")
                return redirect(url_for("login"))
            if session.get("role") not in roles:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


# ==========================================================
# Feature: Estimated Waiting Time Helper
# ==========================================================
def calculate_estimated_wait(doctor_id, appt_date, appt_time, avg_duration_mins=15):
    """
    Computes queue position and estimated delay (in minutes) based on
    earlier pending/confirmed appointments scheduled on the same date.
    Formula: delay = earlier_appointments_count * avg_duration_mins
    """
    row = query_db(
        """
        SELECT COUNT(*) AS ahead_count
        FROM appointments
        WHERE doctor_id = %s
          AND appointment_date = %s
          AND appointment_time < %s
          AND status IN ('pending', 'confirmed')
        """,
        (doctor_id, appt_date, appt_time),
        fetchone=True
    )
    count = row["ahead_count"] if row else 0
    return {
        "patients_ahead": count,
        "estimated_wait_mins": count * avg_duration_mins
    }


# ==========================================================
# Public Routes
# ==========================================================
@app.route("/")
def index():
    departments = query_db("SELECT * FROM departments ORDER BY department_name LIMIT 6")
    doctors_count = query_db("SELECT COUNT(*) AS total FROM doctors", fetchone=True)["total"]
    appointments_count = query_db("SELECT COUNT(*) AS total FROM appointments", fetchone=True)["total"]
    departments_count = query_db("SELECT COUNT(*) AS total FROM departments", fetchone=True)["total"]

    return render_template(
        "index.html",
        departments=departments,
        stats={
            "doctors": doctors_count,
            "appointments": appointments_count,
            "departments": departments_count
        }
    )


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        phone = request.form.get("phone", "").strip()

        if not full_name or not email or len(password) < 8:
            flash("Please enter your name, email, and a password of at least 8 characters.", "danger")
            return render_template("register.html")

        existing = query_db(
            "SELECT user_id FROM users WHERE email = %s",
            (email,),
            fetchone=True
        )

        if existing:
            flash("An account with that email already exists. Please log in.", "warning")
            return render_template("register.html")

        password_hash = generate_password_hash(password)
        connection = get_db_connection()
        cursor = connection.cursor()

        try:
            cursor.execute(
                """
                INSERT INTO users (full_name, email, password_hash, role, phone)
                VALUES (%s, %s, %s, 'patient', %s)
                """,
                (full_name, email, password_hash, phone or None)
            )
            new_user_id = cursor.lastrowid
            connection.commit()
            create_notification(
                new_user_id,
                "announcement",
                "Welcome to CarePoint Patient Portal",
                "Your account is active. Complete your health profile and book consultations with our specialists anytime.",
                url_for("patient_profile")
            )
            flash("Registration successful! You can now log in.", "success")
            return redirect(url_for("login"))
        except Exception as e:
            connection.rollback()
            flash(f"Registration failed: {e}", "danger")
        finally:
            cursor.close()
            connection.close()

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        user = query_db(
            """
            SELECT user_id, full_name, email, password_hash, role
            FROM users
            WHERE email = %s
            """,
            (email,),
            fetchone=True
        )

        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["user_id"]
            session["full_name"] = user["full_name"]
            session["role"] = user["role"]

            flash(f"Welcome back, {user['full_name']}!", "success")
            if user["role"] == "admin":
                return redirect(url_for("admin_dashboard"))
            elif user["role"] == "doctor":
                return redirect(url_for("doctor_dashboard"))
            return redirect(url_for("patient_dashboard"))

        flash("Invalid email or password. Please try again.", "danger")

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been securely logged out.", "info")
    return redirect(url_for("index"))


# ==========================================================
# Doctors Listing & Search (Phase 10 Feature #4)
# ==========================================================
@app.route("/doctors")
def doctors():
    department_id = request.args.get("department_id", "").strip()
    search_query = request.args.get("q", "").strip()

    departments = query_db("SELECT department_id, department_name FROM departments ORDER BY department_name")

    sql = """
        SELECT d.doctor_id, u.full_name, d.qualification,
               d.consultation_fee, d.experience_years, d.bio,
               dep.department_name, dep.department_id
        FROM doctors d
        JOIN users u ON u.user_id = d.user_id
        JOIN departments dep ON dep.department_id = d.department_id
        WHERE 1=1
    """
    params = []

    if department_id.isdigit():
        sql += " AND d.department_id = %s"
        params.append(int(department_id))

    if search_query:
        sql += " AND (u.full_name LIKE %s OR d.qualification LIKE %s OR dep.department_name LIKE %s)"
        pattern = f"%{search_query}%"
        params.extend([pattern, pattern, pattern])

    sql += " ORDER BY u.full_name"

    doctor_list = query_db(sql, tuple(params))

    return render_template(
        "doctors.html",
        doctors=doctor_list,
        departments=departments,
        selected_dept=int(department_id) if department_id.isdigit() else "",
        search_query=search_query
    )


# ==========================================================
# Patient Portal Helpers & Routes
# ==========================================================
def _get_patient_profile(patient_id):
    user = query_db(
        """
        SELECT user_id, full_name, email, phone, date_of_birth, gender,
               blood_group, emergency_contact_name, emergency_contact_phone,
               address, created_at
        FROM users
        WHERE user_id = %s AND role = 'patient'
        """,
        (patient_id,),
        fetchone=True
    )
    if not user:
        return None
    profile = dict(user)
    profile["patient_code"] = f"PAT-{int(user['user_id']):04d}"
    profile["dob_iso"] = str(user["date_of_birth"])[:10] if user.get("date_of_birth") else ""
    profile["age"] = compute_age(user.get("date_of_birth"))
    return profile


def _get_patient_appointments(patient_id):
    today_str = date.today().isoformat()
    appointments = query_db(
        """
        SELECT a.appointment_id, a.patient_id, a.doctor_id, a.appointment_date,
               a.appointment_time, a.reason, a.status, a.consultation_notes,
               a.qr_token, a.checked_in, a.checked_in_at, a.created_at,
               u.full_name AS doctor_name, d.qualification,
               d.consultation_fee, d.experience_years, dep.department_name
        FROM appointments a
        JOIN doctors d ON d.doctor_id = a.doctor_id
        JOIN users u ON u.user_id = d.user_id
        JOIN departments dep ON dep.department_id = d.department_id
        WHERE a.patient_id = %s
        ORDER BY a.appointment_date DESC, a.appointment_time DESC
        """,
        (patient_id,)
    )

    prescriptions = query_db(
        """
        SELECT p.prescription_id, p.appointment_id, p.medicine_name,
               p.quantity, p.unit_type, p.dosage, p.duration_days,
               p.instructions, p.dispense_status, p.created_at,
               u.full_name AS doctor_name, dep.department_name,
               a.appointment_date, a.appointment_time
        FROM prescriptions p
        JOIN appointments a ON a.appointment_id = p.appointment_id
        JOIN doctors d ON d.doctor_id = p.doctor_id
        JOIN users u ON u.user_id = d.user_id
        JOIN departments dep ON dep.department_id = d.department_id
        WHERE p.patient_id = %s
        ORDER BY p.created_at DESC
        """,
        (patient_id,)
    )

    feedback_rows = query_db(
        "SELECT appointment_id, feedback_id, doctor_rating, hospital_rating FROM patient_feedback WHERE patient_id = %s",
        (patient_id,)
    )
    feedback_by_appt = {f["appointment_id"]: f for f in feedback_rows if f.get("appointment_id")}

    appt_prescriptions_map = {}
    for p in prescriptions:
        aid = p["appointment_id"]
        p_dict = dict(p)
        p_dict["created_str"] = str(p["created_at"])[:10]
        p_dict["doctor_display_name"] = format_doctor_name(p["doctor_name"])
        appt_prescriptions_map.setdefault(aid, []).append(p_dict)

    enriched = []
    for appt in appointments:
        appt_dict = dict(appt)
        appt_date_str = str(appt["appointment_date"])[:10]
        appt_time_str = str(appt["appointment_time"])[:8]
        appt_dict["appointment_date"] = appt_date_str
        appt_dict["appointment_time_raw"] = appt_time_str[:5]
        appt_dict["formatted_date"] = format_date_display(appt_date_str)
        appt_dict["formatted_time"] = format_time_display(appt["appointment_time"])
        appt_dict["doctor_display_name"] = format_doctor_name(appt["doctor_name"])
        appt_dict["is_upcoming"] = (appt_date_str >= today_str) and (appt["status"] in ("pending", "confirmed"))

        if appt["status"] in ("pending", "confirmed") and appt_date_str >= today_str:
            wait_info = calculate_estimated_wait(appt["doctor_id"], appt["appointment_date"], appt["appointment_time"])
            appt_dict["patients_ahead"] = wait_info["patients_ahead"]
            appt_dict["estimated_wait_mins"] = wait_info["estimated_wait_mins"]
        else:
            appt_dict["patients_ahead"] = 0
            appt_dict["estimated_wait_mins"] = None

        aid = appt["appointment_id"]
        appt_dict["prescriptions"] = appt_prescriptions_map.get(aid, [])
        appt_dict["medicines_count"] = len(appt_dict["prescriptions"])
        appt_dict["total_tablets"] = sum(pr["quantity"] for pr in appt_dict["prescriptions"])
        appt_dict["feedback"] = feedback_by_appt.get(aid)
        enriched.append(appt_dict)

    return enriched, prescriptions


def _compute_patient_stats(enriched_appointments, prescriptions):
    upcoming_appointments = [a for a in enriched_appointments if a["is_upcoming"]]
    upcoming_sorted = sorted(
        upcoming_appointments,
        key=lambda a: (a["appointment_date"], a["appointment_time_raw"])
    )
    next_appointment = upcoming_sorted[0] if upcoming_sorted else None
    completed_count = sum(1 for a in enriched_appointments if a["status"] == "completed")
    cancelled_count = sum(1 for a in enriched_appointments if a["status"] in ("cancelled", "rejected"))
    total_tablets = sum(p["quantity"] for p in prescriptions)

    stats = {
        "total_bookings": len(enriched_appointments),
        "upcoming_count": len(upcoming_appointments),
        "completed_count": completed_count,
        "cancelled_count": cancelled_count,
        "total_prescriptions": len(prescriptions),
        "total_tablets_provided": total_tablets,
    }
    return stats, upcoming_sorted, next_appointment


@app.route("/patient")
@login_required
@role_required("patient")
def patient_dashboard():
    patient_id = session["user_id"]
    today_str = date.today().isoformat()
    patient = _get_patient_profile(patient_id)
    enriched_appointments, prescriptions = _get_patient_appointments(patient_id)
    stats, upcoming_appointments, next_appointment = _compute_patient_stats(enriched_appointments, prescriptions)

    recent_records = query_db(
        """
        SELECT r.*, duser.full_name AS doctor_name
        FROM medical_records r
        LEFT JOIN doctors d ON d.doctor_id = r.doctor_id
        LEFT JOIN users duser ON duser.user_id = d.user_id
        WHERE r.patient_id = %s
        ORDER BY r.report_date DESC, r.record_id DESC
        LIMIT 4
        """,
        (patient_id,)
    )

    return render_template(
        "patient_dashboard.html",
        patient=patient,
        appointments=enriched_appointments,
        upcoming_appointments=upcoming_appointments,
        next_appointment=next_appointment,
        prescriptions=prescriptions,
        recent_records=recent_records,
        today=today_str,
        stats=stats,
        upcoming_count=stats["upcoming_count"],
        completed_count=stats["completed_count"],
        cancelled_count=stats["cancelled_count"],
    )


@app.route("/patient/appointments")
@login_required
@role_required("patient")
def patient_appointments():
    patient_id = session["user_id"]
    patient = _get_patient_profile(patient_id)
    enriched_appointments, prescriptions = _get_patient_appointments(patient_id)
    stats, upcoming_appointments, next_appointment = _compute_patient_stats(enriched_appointments, prescriptions)

    search_q = request.args.get("q", "").strip().lower()
    status_filter = request.args.get("status", "").strip().lower()
    date_filter = request.args.get("date", "").strip()

    filtered = enriched_appointments
    if search_q:
        filtered = [
            a for a in filtered
            if search_q in a["doctor_display_name"].lower()
            or search_q in a["department_name"].lower()
            or search_q in (a.get("reason") or "").lower()
            or search_q in f"cp-{a['appointment_id']:04d}"
        ]
    if status_filter:
        filtered = [a for a in filtered if a["status"] == status_filter]
    if date_filter:
        filtered = [a for a in filtered if a["appointment_date"] == date_filter]

    return render_template(
        "patient_appointments.html",
        patient=patient,
        appointments=filtered,
        all_appointments_count=len(enriched_appointments),
        stats=stats,
        search_q=request.args.get("q", "").strip(),
        status_filter=status_filter,
        date_filter=date_filter,
        today=date.today().isoformat(),
    )


@app.route("/patient/appointment/<int:appointment_id>")
@login_required
@role_required("patient")
def patient_appointment_detail(appointment_id):
    patient_id = session["user_id"]
    patient = _get_patient_profile(patient_id)
    enriched_appointments, _ = _get_patient_appointments(patient_id)
    appt = next((a for a in enriched_appointments if a["appointment_id"] == appointment_id), None)
    if not appt:
        exists = query_db("SELECT appointment_id FROM appointments WHERE appointment_id = %s", (appointment_id,), fetchone=True)
        abort(403 if exists else 404)

    availabilities = query_db(
        """
        SELECT available_date, start_time, end_time, slot_duration_mins
        FROM doctor_availability
        WHERE doctor_id = %s AND available_date >= CURDATE()
        ORDER BY available_date, start_time
        """,
        (appt["doctor_id"],)
    )

    verify_url = url_for("verify_appointment_pass", qr_token=appt["qr_token"], _external=True) if appt.get("qr_token") else ""
    return render_template(
        "patient_appointment_detail.html",
        patient=patient,
        appt=appt,
        availabilities=availabilities,
        verify_url=verify_url,
        today=date.today().isoformat(),
    )


@app.route("/patient/appointment/<int:appointment_id>/reschedule", methods=["POST"])
@login_required
@role_required("patient")
def reschedule_appointment(appointment_id):
    patient_id = session["user_id"]
    appt = query_db(
        """
        SELECT a.*, u.full_name AS doctor_name
        FROM appointments a
        JOIN doctors d ON d.doctor_id = a.doctor_id
        JOIN users u ON u.user_id = d.user_id
        WHERE a.appointment_id = %s
        """,
        (appointment_id,),
        fetchone=True
    )
    if not appt:
        abort(404)
    if appt["patient_id"] != patient_id:
        abort(403)
    if appt["status"] not in ("pending", "confirmed"):
        flash("Only pending or confirmed appointments can be rescheduled.", "warning")
        return redirect(url_for("patient_appointments"))

    new_date_str = request.form.get("appointment_date", "").strip()
    new_time_str = request.form.get("appointment_time", "").strip()
    new_reason = request.form.get("reason", "").strip() or appt.get("reason") or "General Consultation"

    try:
        new_date = date.fromisoformat(new_date_str)
        new_time = datetime.strptime(new_time_str[:5], "%H:%M").time()
        if new_date < date.today():
            flash("Please choose today or a future date for rescheduling.", "warning")
            return redirect(request.referrer or url_for("patient_appointment_detail", appointment_id=appointment_id))
    except ValueError:
        flash("Invalid date or time provided for rescheduling.", "danger")
        return redirect(request.referrer or url_for("patient_appointment_detail", appointment_id=appointment_id))

    availability = query_db(
        """
        SELECT availability_id
        FROM doctor_availability
        WHERE doctor_id = %s
          AND available_date = %s
          AND start_time <= %s
          AND end_time > %s
        """,
        (appt["doctor_id"], new_date, new_time, new_time),
        fetchone=True
    )
    if not availability:
        flash("The doctor is not available during the selected reschedule window. Please pick a scheduled OPD slot.", "warning")
        return redirect(request.referrer or url_for("patient_appointment_detail", appointment_id=appointment_id))

    connection = get_db_connection()
    cursor = connection.cursor()
    try:
        cursor.execute(
            """
            SELECT appointment_id
            FROM appointments
            WHERE doctor_id = %s
              AND appointment_date = %s
              AND appointment_time = %s
              AND status IN ('pending', 'confirmed')
              AND appointment_id != %s
            FOR UPDATE
            """,
            (appt["doctor_id"], new_date, new_time, appointment_id)
        )
        if cursor.fetchone():
            connection.rollback()
            flash("That time slot is already booked by another patient. Please pick another time.", "danger")
            return redirect(request.referrer or url_for("patient_appointment_detail", appointment_id=appointment_id))

        cursor.execute(
            """
            UPDATE appointments
            SET appointment_date = %s,
                appointment_time = %s,
                reason = %s,
                status = 'pending',
                qr_token = NULL,
                checked_in = 0,
                checked_in_at = NULL,
                updated_at = CURRENT_TIMESTAMP
            WHERE appointment_id = %s AND patient_id = %s
            """,
            (new_date, new_time, new_reason, appointment_id, patient_id)
        )
        connection.commit()

        doc_disp = format_doctor_name(appt["doctor_name"])
        create_notification(
            patient_id,
            "schedule_change",
            f"Appointment Rescheduled ({doc_disp})",
            f"Your appointment #CP-{appointment_id:04d} has been moved to {format_date_display(new_date)} at {format_time_display(new_time)} and is awaiting doctor confirmation.",
            url_for("patient_appointment_detail", appointment_id=appointment_id)
        )
        flash(
            f"Appointment rescheduled to {format_date_display(new_date)} at {format_time_display(new_time)}.",
            "success"
        )
    except Exception as e:
        connection.rollback()
        flash(f"Could not reschedule appointment: {e}", "danger")
    finally:
        cursor.close()
        connection.close()

    return redirect(url_for("patient_appointment_detail", appointment_id=appointment_id))


@app.route("/patient/appointment/<int:appointment_id>/confirmation")
@login_required
def appointment_confirmation_view(appointment_id):
    appt = query_db(
        """
        SELECT a.*, p.full_name AS patient_name, p.email AS patient_email, p.phone AS patient_phone,
               duser.full_name AS doctor_name, d.qualification, d.consultation_fee, dep.department_name
        FROM appointments a
        JOIN users p ON p.user_id = a.patient_id
        JOIN doctors d ON d.doctor_id = a.doctor_id
        JOIN users duser ON duser.user_id = d.user_id
        JOIN departments dep ON dep.department_id = d.department_id
        WHERE a.appointment_id = %s
        """,
        (appointment_id,),
        fetchone=True
    )
    if not appt:
        abort(404)
    if session.get("role") == "patient" and appt["patient_id"] != session.get("user_id"):
        abort(403)

    appt_dict = dict(appt)
    appt_dict["doctor_display_name"] = format_doctor_name(appt["doctor_name"])
    appt_dict["formatted_date"] = format_date_display(appt["appointment_date"])
    appt_dict["formatted_time"] = format_time_display(appt["appointment_time"])
    wait_info = calculate_estimated_wait(appt["doctor_id"], appt["appointment_date"], appt["appointment_time"])
    appt_dict["patients_ahead"] = wait_info["patients_ahead"]
    appt_dict["estimated_wait_mins"] = wait_info["estimated_wait_mins"]
    verify_url = url_for("verify_appointment_pass", qr_token=appt["qr_token"], _external=True) if appt.get("qr_token") else ""
    return render_template("appointment_confirmation.html", appt=appt_dict, verify_url=verify_url)


@app.route("/patient/appointment/<int:appointment_id>/pdf")
@login_required
def download_appointment_pdf(appointment_id):
    appt = query_db(
        """
        SELECT a.*, p.full_name AS patient_name, p.email AS patient_email, p.phone AS patient_phone,
               duser.full_name AS doctor_name, d.qualification, d.consultation_fee, dep.department_name
        FROM appointments a
        JOIN users p ON p.user_id = a.patient_id
        JOIN doctors d ON d.doctor_id = a.doctor_id
        JOIN users duser ON duser.user_id = d.user_id
        JOIN departments dep ON dep.department_id = d.department_id
        WHERE a.appointment_id = %s
        """,
        (appointment_id,),
        fetchone=True
    )
    if not appt:
        abort(404)
    if session.get("role") == "patient" and appt["patient_id"] != session.get("user_id"):
        abort(403)

    appt_dict = dict(appt)
    appt_dict["doctor_display_name"] = format_doctor_name(appt["doctor_name"])
    appt_dict["formatted_date"] = format_date_display(appt["appointment_date"])
    appt_dict["formatted_time"] = format_time_display(appt["appointment_time"])
    wait_info = calculate_estimated_wait(appt["doctor_id"], appt["appointment_date"], appt["appointment_time"])
    appt_dict["patients_ahead"] = wait_info["patients_ahead"]
    appt_dict["estimated_wait_mins"] = wait_info["estimated_wait_mins"]

    pdf_bytes = generate_appointment_confirmation_pdf(appt_dict)
    filename = f"CarePoint_Appointment_CP-{appointment_id:04d}.pdf"
    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


@app.route("/patient/profile", methods=["GET", "POST"])
@login_required
@role_required("patient")
def patient_profile():
    patient_id = session["user_id"]
    valid_blood_groups = {"", "A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"}
    valid_genders = {"", "Male", "Female", "Other", "Prefer not to say"}

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        phone = request.form.get("phone", "").strip()
        dob_str = request.form.get("date_of_birth", "").strip()
        gender = request.form.get("gender", "").strip()
        blood_group = request.form.get("blood_group", "").strip().upper()
        ec_name = request.form.get("emergency_contact_name", "").strip()
        ec_phone = request.form.get("emergency_contact_phone", "").strip()
        address = request.form.get("address", "").strip()

        if not full_name or len(full_name) < 2 or len(full_name) > 150:
            flash("Please provide a valid full name (2–150 characters).", "danger")
            return redirect(url_for("patient_profile"))

        if phone and not re.match(r"^[0-9+\-\s()]{7,20}$", phone):
            flash("Please enter a valid contact phone number (7–20 digits/characters).", "danger")
            return redirect(url_for("patient_profile"))

        if ec_phone and not re.match(r"^[0-9+\-\s()]{7,20}$", ec_phone):
            flash("Please enter a valid emergency contact phone number.", "danger")
            return redirect(url_for("patient_profile"))

        if blood_group not in valid_blood_groups:
            flash("Please select a valid blood group.", "danger")
            return redirect(url_for("patient_profile"))

        if gender not in valid_genders:
            flash("Please select a valid gender option.", "danger")
            return redirect(url_for("patient_profile"))

        dob_val = None
        if dob_str:
            try:
                dob_parsed = date.fromisoformat(dob_str)
                if dob_parsed > date.today() or dob_parsed.year < 1900:
                    flash("Date of birth must be a valid past date.", "danger")
                    return redirect(url_for("patient_profile"))
                dob_val = dob_parsed.isoformat()
            except ValueError:
                flash("Invalid date of birth format.", "danger")
                return redirect(url_for("patient_profile"))

        query_db(
            """
            UPDATE users
            SET full_name = %s,
                phone = %s,
                date_of_birth = %s,
                gender = %s,
                blood_group = %s,
                emergency_contact_name = %s,
                emergency_contact_phone = %s,
                address = %s
            WHERE user_id = %s AND role = 'patient'
            """,
            (
                full_name,
                phone or None,
                dob_val,
                gender or None,
                blood_group or None,
                ec_name or None,
                ec_phone or None,
                address or None,
                patient_id,
            ),
            commit=True,
        )
        session["full_name"] = full_name
        flash("Your patient profile has been updated securely.", "success")
        return redirect(url_for("patient_profile"))

    patient = _get_patient_profile(patient_id)
    return render_template("patient_profile.html", patient=patient)


@app.route("/patient/records")
@login_required
@role_required("patient")
def patient_records():
    patient_id = session["user_id"]
    patient = _get_patient_profile(patient_id)
    enriched_appointments, prescriptions = _get_patient_appointments(patient_id)
    consultations = [a for a in enriched_appointments if a["status"] == "completed" or a.get("consultation_notes")]

    records = query_db(
        """
        SELECT r.*, duser.full_name AS doctor_name
        FROM medical_records r
        LEFT JOIN doctors d ON d.doctor_id = r.doctor_id
        LEFT JOIN users duser ON duser.user_id = d.user_id
        WHERE r.patient_id = %s
        ORDER BY r.report_date DESC, r.record_id DESC
        """,
        (patient_id,)
    )
    enriched_records = []
    for rec in records:
        r_dict = dict(rec)
        r_dict["doctor_display_name"] = format_doctor_name(rec["doctor_name"]) if rec.get("doctor_name") else rec.get("uploaded_by")
        r_dict["formatted_date"] = format_date_display(rec["report_date"])
        enriched_records.append(r_dict)

    lab_reports = [r for r in enriched_records if r["record_type"] in ("Lab Report", "Diagnostic Imaging")]
    documents = [r for r in enriched_records if r["record_type"] not in ("Lab Report", "Diagnostic Imaging")]

    return render_template(
        "patient_records.html",
        patient=patient,
        records=enriched_records,
        lab_reports=lab_reports,
        documents=documents,
        consultations=consultations,
        prescriptions=prescriptions,
        today=date.today().isoformat(),
    )


def _validate_upload_magic(file_storage, ext: str) -> bool:
    head = file_storage.stream.read(16)
    file_storage.stream.seek(0)
    if ext == ".pdf":
        return head.startswith(b"%PDF")
    if ext == ".png":
        return head.startswith(b"\x89PNG\r\n\x1a\n")
    if ext in (".jpg", ".jpeg"):
        return head.startswith(b"\xff\xd8\xff")
    if ext in (".txt", ".csv"):
        return b"\x00" not in head
    return False


@app.route("/patient/records/upload", methods=["POST"])
@login_required
@role_required("patient")
def upload_medical_record():
    patient_id = session["user_id"]
    title = request.form.get("title", "").strip()
    record_type = request.form.get("record_type", "Patient Upload").strip()
    report_date_str = request.form.get("report_date", "").strip()
    description = request.form.get("description", "").strip()
    uploaded_file = request.files.get("document")

    allowed_types = {"Lab Report", "Diagnostic Imaging", "Consultation Note", "Discharge Summary", "Patient Upload"}
    if record_type not in allowed_types:
        record_type = "Patient Upload"

    if not title or len(title) < 3 or len(title) > 200:
        flash("Please provide a valid document title (3–200 characters).", "danger")
        return redirect(url_for("patient_records"))

    try:
        rep_date = date.fromisoformat(report_date_str) if report_date_str else date.today()
        if rep_date > date.today():
            flash("Report date cannot be in the future.", "warning")
            return redirect(url_for("patient_records"))
    except ValueError:
        flash("Invalid report date format.", "danger")
        return redirect(url_for("patient_records"))

    if not uploaded_file or not uploaded_file.filename:
        flash("Please select a medical document file to upload (PDF, PNG, JPG, TXT, or CSV).", "danger")
        return redirect(url_for("patient_records"))

    safe_orig = secure_filename(uploaded_file.filename)
    _, ext = os.path.splitext(safe_orig.lower())
    if ext not in ALLOWED_RECORD_EXTENSIONS:
        flash("Unsupported file type. Allowed formats: PDF, PNG, JPG, JPEG, TXT, CSV.", "danger")
        return redirect(url_for("patient_records"))

    if not _validate_upload_magic(uploaded_file, ext):
        flash("Uploaded file content does not match the selected file extension.", "danger")
        return redirect(url_for("patient_records"))

    stored_name = f"pat_{patient_id}_{uuid.uuid4().hex}{ext}"
    dest_path = os.path.join(UPLOAD_FOLDER, stored_name)
    uploaded_file.save(dest_path)
    file_size = os.path.getsize(dest_path)

    query_db(
        """
        INSERT INTO medical_records
            (patient_id, record_type, title, description, report_date,
             file_name, stored_path, file_size, mime_type, uploaded_by)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            patient_id,
            record_type,
            title,
            description or "Uploaded by patient via CarePoint Portal.",
            rep_date.isoformat(),
            safe_orig,
            stored_name,
            file_size,
            uploaded_file.mimetype or "application/octet-stream",
            session.get("full_name", "Patient"),
        ),
        commit=True,
    )
    create_notification(
        patient_id,
        "schedule_change",
        "Medical Document Uploaded",
        f"'{title}' ({record_type}) has been securely saved to your Medical Records.",
        url_for("patient_records")
    )
    flash(f"Document '{title}' uploaded securely to your medical records.", "success")
    return redirect(url_for("patient_records"))


@app.route("/patient/records/download/<int:record_id>")
@login_required
@role_required("patient")
def download_medical_record(record_id):
    patient_id = session["user_id"]
    record = query_db(
        """
        SELECT r.*, duser.full_name AS doctor_name
        FROM medical_records r
        LEFT JOIN doctors d ON d.doctor_id = r.doctor_id
        LEFT JOIN users duser ON duser.user_id = d.user_id
        WHERE r.record_id = %s
        """,
        (record_id,),
        fetchone=True
    )
    if not record:
        abort(404)
    if record["patient_id"] != patient_id:
        abort(403)

    if record.get("stored_path"):
        safe_stored = os.path.basename(record["stored_path"])
        full_path = os.path.join(UPLOAD_FOLDER, safe_stored)
        if os.path.isfile(full_path):
            return send_from_directory(
                UPLOAD_FOLDER,
                safe_stored,
                as_attachment=True,
                download_name=record.get("file_name") or safe_stored
            )

    patient = _get_patient_profile(patient_id)
    rec_dict = dict(record)
    if rec_dict.get("doctor_name"):
        rec_dict["doctor_name"] = format_doctor_name(rec_dict["doctor_name"])
    pdf_bytes = generate_medical_record_pdf(rec_dict, patient)
    filename = f"CarePoint_Medical_Record_{record_id:04d}.pdf"
    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


@app.route("/patient/prescriptions")
@login_required
@role_required("patient")
def patient_prescriptions():
    patient_id = session["user_id"]
    patient = _get_patient_profile(patient_id)
    enriched_appointments, prescriptions = _get_patient_appointments(patient_id)
    presc_appts = [a for a in enriched_appointments if a["medicines_count"] > 0]
    return render_template(
        "patient_prescriptions.html",
        patient=patient,
        prescriptions=prescriptions,
        presc_appts=presc_appts,
    )


@app.route("/patient/notifications")
@login_required
@role_required("patient")
def patient_notifications():
    patient_id = session["user_id"]
    patient = _get_patient_profile(patient_id)
    cat_filter = request.args.get("category", "").strip()
    sql = """
        SELECT notification_id, category, title, message, link_url, is_read, created_at
        FROM notifications
        WHERE user_id = %s
    """
    params = [patient_id]
    if cat_filter:
        sql += " AND category = %s"
        params.append(cat_filter)
    sql += " ORDER BY is_read ASC, created_at DESC, notification_id DESC"
    notifications = query_db(sql, tuple(params))
    return render_template(
        "patient_notifications.html",
        patient=patient,
        notifications=notifications,
        selected_category=cat_filter,
    )


@app.route("/patient/notifications/read/<int:notification_id>", methods=["POST"])
@login_required
def mark_notification_read(notification_id):
    uid = session["user_id"]
    notif = query_db("SELECT user_id FROM notifications WHERE notification_id = %s", (notification_id,), fetchone=True)
    if not notif:
        if request.is_json:
            return jsonify({"error": "Not found"}), 404
        abort(404)
    if notif["user_id"] != uid:
        abort(403)

    query_db("UPDATE notifications SET is_read = 1 WHERE notification_id = %s AND user_id = %s", (notification_id, uid), commit=True)
    if request.is_json:
        return jsonify({"ok": True})
    return redirect(request.referrer or url_for("patient_notifications"))


@app.route("/patient/notifications/read-all", methods=["POST"])
@login_required
def mark_all_notifications_read():
    uid = session["user_id"]
    query_db("UPDATE notifications SET is_read = 1 WHERE user_id = %s", (uid,), commit=True)
    if request.is_json:
        return jsonify({"ok": True})
    flash("All notifications marked as read.", "info")
    return redirect(request.referrer or url_for("patient_notifications"))


@app.route("/patient/feedback", methods=["GET", "POST"])
@login_required
@role_required("patient")
def patient_feedback():
    patient_id = session["user_id"]
    if request.method == "POST":
        appt_id_raw = request.form.get("appointment_id", "").strip()
        doctor_id_raw = request.form.get("doctor_id", "").strip()
        doc_rating_raw = request.form.get("doctor_rating", "").strip()
        hosp_rating_raw = request.form.get("hospital_rating", "").strip()
        comments = request.form.get("comments", "").strip()
        would_rec = 1 if request.form.get("would_recommend") in ("1", "on", "true", "yes") else 0

        try:
            doc_rating = int(doc_rating_raw)
            hosp_rating = int(hosp_rating_raw)
            if not (1 <= doc_rating <= 5 and 1 <= hosp_rating <= 5):
                raise ValueError("Ratings out of range")
        except ValueError:
            flash("Please provide valid star ratings between 1 and 5.", "danger")
            return redirect(request.referrer or url_for("patient_feedback"))

        if not comments or len(comments) < 5:
            flash("Please share a brief comment (at least 5 characters) about your experience.", "warning")
            return redirect(request.referrer or url_for("patient_feedback"))

        appt_id = int(appt_id_raw) if appt_id_raw.isdigit() else None
        doctor_id = int(doctor_id_raw) if doctor_id_raw.isdigit() else None

        if appt_id:
            appt = query_db(
                "SELECT appointment_id, doctor_id, patient_id FROM appointments WHERE appointment_id = %s",
                (appt_id,),
                fetchone=True
            )
            if not appt or appt["patient_id"] != patient_id:
                abort(403)
            doctor_id = appt["doctor_id"]

            existing_fb = query_db(
                "SELECT feedback_id FROM patient_feedback WHERE patient_id = %s AND appointment_id = %s",
                (patient_id, appt_id),
                fetchone=True
            )
            if existing_fb:
                query_db(
                    """
                    UPDATE patient_feedback
                    SET doctor_rating = %s, hospital_rating = %s, comments = %s, would_recommend = %s
                    WHERE feedback_id = %s
                    """,
                    (doc_rating, hosp_rating, comments, would_rec, existing_fb["feedback_id"]),
                    commit=True
                )
                flash("Your consultation feedback has been updated. Thank you!", "success")
                return redirect(url_for("patient_feedback"))

        query_db(
            """
            INSERT INTO patient_feedback
                (patient_id, appointment_id, doctor_id, doctor_rating, hospital_rating, comments, would_recommend)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (patient_id, appt_id, doctor_id, doc_rating, hosp_rating, comments, would_rec),
            commit=True
        )
        flash("Thank you for your valuable feedback! It helps us improve CarePoint services.", "success")
        return redirect(url_for("patient_feedback"))

    patient = _get_patient_profile(patient_id)
    enriched_appointments, _ = _get_patient_appointments(patient_id)
    completed_appts = [a for a in enriched_appointments if a["status"] == "completed"]
    doctors_list = query_db(
        """
        SELECT d.doctor_id, u.full_name, dep.department_name
        FROM doctors d
        JOIN users u ON u.user_id = d.user_id
        JOIN departments dep ON dep.department_id = d.department_id
        ORDER BY u.full_name
        """
    )
    feedback_list = query_db(
        """
        SELECT f.*, u.full_name AS doctor_name, dep.department_name
        FROM patient_feedback f
        LEFT JOIN doctors d ON d.doctor_id = f.doctor_id
        LEFT JOIN users u ON u.user_id = d.user_id
        LEFT JOIN departments dep ON dep.department_id = d.department_id
        WHERE f.patient_id = %s
        ORDER BY f.created_at DESC, f.feedback_id DESC
        """,
        (patient_id,)
    )
    return render_template(
        "patient_feedback.html",
        patient=patient,
        completed_appts=completed_appts,
        doctors=doctors_list,
        feedback_list=feedback_list,
    )


@app.route("/verify-appointment/<qr_token>")
@login_required
def verify_appointment_pass(qr_token):
    appt = query_db(
        """
        SELECT a.*, p.full_name AS patient_name, p.phone AS patient_phone, p.email AS patient_email,
               duser.full_name AS doctor_name, d.qualification, dep.department_name
        FROM appointments a
        JOIN users p ON p.user_id = a.patient_id
        JOIN doctors d ON d.doctor_id = a.doctor_id
        JOIN users duser ON duser.user_id = d.user_id
        JOIN departments dep ON dep.department_id = d.department_id
        WHERE a.qr_token = %s
        """,
        (qr_token,),
        fetchone=True
    )
    if not appt:
        abort(404)

    if session.get("role") == "patient" and appt["patient_id"] != session.get("user_id"):
        abort(403)

    appt_dict = dict(appt)
    appt_dict["doctor_display_name"] = format_doctor_name(appt["doctor_name"])
    appt_dict["formatted_date"] = format_date_display(appt["appointment_date"])
    appt_dict["formatted_time"] = format_time_display(appt["appointment_time"])
    return render_template("verify_pass.html", appt=appt_dict)


@app.route("/staff/verify-appointment", methods=["POST"])
@login_required
@role_required("doctor", "admin")
def staff_verify_appointment():
    code = request.form.get("qr_token", "").strip().upper()
    action = request.form.get("action", "lookup").strip()
    if not code:
        flash("Please enter a QR Pass Verification Code.", "warning")
        return redirect(request.referrer or url_for("doctor_dashboard"))

    appt = query_db(
        "SELECT appointment_id, patient_id, qr_token, status, checked_in FROM appointments WHERE qr_token = %s",
        (code,),
        fetchone=True
    )
    if not appt:
        flash(f"No confirmed appointment found for verification code '{code}'.", "danger")
        return redirect(request.referrer or url_for("doctor_dashboard"))

    if action == "checkin":
        query_db(
            "UPDATE appointments SET checked_in = 1, checked_in_at = CURRENT_TIMESTAMP WHERE appointment_id = %s",
            (appt["appointment_id"],),
            commit=True
        )
        create_notification(
            appt["patient_id"],
            "confirmation",
            "Checked In at OPD Reception",
            f"Your QR pass {code} for Appointment #CP-{appt['appointment_id']:04d} has been verified at reception.",
            url_for("patient_appointment_detail", appointment_id=appt["appointment_id"])
        )
        flash(f"Appointment #CP-{appt['appointment_id']:04d} verified and marked as Checked-In.", "success")

    return redirect(url_for("verify_appointment_pass", qr_token=code))


@app.route("/api/assistant", methods=["POST"])
@login_required
def api_hospital_assistant():
    data = request.get_json(silent=True) or {}
    message = str(data.get("message", "")).strip()
    if not message:
        return jsonify({"reply": "Hello! Ask me about CarePoint departments, doctors, appointment booking, OPD timings, or navigating your Patient Portal."})

    lower = message.lower()

    # Safety Guardrail: Never give medical diagnoses or emergency advice
    emergency_terms = [
        "chest pain", "heart attack", "stroke", "bleeding", "unconscious", "can't breathe",
        "shortness of breath", "difficulty breathing", "suicide", "overdose", "seizure", "emergency"
    ]
    diagnostic_terms = [
        "diagnose", "diagnosis", "what disease", "what do i have", "which medicine should i take",
        "prescribe", "dosage for", "treat my", "cure my", "medical advice"
    ]

    if any(t in lower for t in emergency_terms):
        return jsonify({
            "reply": (
                "If you or someone nearby is experiencing a medical emergency, please call our 24/7 Emergency Helpline immediately at "
                f"{HOSPITAL_INFO['helpline']} or visit the CarePoint Emergency Ward at {HOSPITAL_INFO['address']}. "
                "I cannot provide emergency medical guidance."
            ),
            "links": [{"label": "View Bed & Emergency Capacity", "url": url_for("hospital_beds_view")}]
        })

    if any(t in lower for t in diagnostic_terms):
        return jsonify({
            "reply": (
                "I am a hospital navigation assistant and cannot provide medical diagnoses, prescribe medications, or offer clinical treatment advice. "
                "Please book an appointment with one of our certified specialists for a proper medical evaluation."
            ),
            "links": [{"label": "Find a Specialist Doctor", "url": url_for("doctors")}]
        })

    # Live database lookups for helpful non-clinical assistance
    if any(k in lower for k in ["department", "special", "cardio", "neuro", "pediatric", "ortho", "general medicine"]):
        depts = query_db("SELECT department_id, department_name, description FROM departments ORDER BY department_name")
        matched = [d for d in depts if d["department_name"].lower() in lower]
        if matched:
            d = matched[0]
            docs = query_db(
                """
                SELECT u.full_name, d.consultation_fee
                FROM doctors d
                JOIN users u ON u.user_id = d.user_id
                WHERE d.department_id = %s
                """,
                (d["department_id"],)
            )
            doc_text = ", ".join(f"{format_doctor_name(x['full_name'])} (Rs. {float(x['consultation_fee']):.0f})" for x in docs) or "Specialists available via directory"
            return jsonify({
                "reply": f"{d['department_name']}: {d['description'] or 'Specialized care wing.'} Specialists: {doc_text}.",
                "links": [{"label": f"Browse {d['department_name']} Doctors", "url": url_for("doctors", department_id=d["department_id"])}]
            })
        dept_names = ", ".join(d["department_name"] for d in depts)
        return jsonify({
            "reply": f"CarePoint Hospital currently offers these clinical departments: {dept_names}. You can filter specialists by department on the Doctors page.",
            "links": [{"label": "Browse All Departments & Doctors", "url": url_for("doctors")}]
        })

    if any(k in lower for k in ["book", "appointment", "schedule", "reschedule", "cancel", "slot"]):
        return jsonify({
            "reply": (
                "To book an appointment: 1) Open 'Find a Doctor', 2) Choose a specialist and click 'Book Appointment', "
                "3) Pick an available date and time slot, enter your reason for visit, and confirm. "
                "You can reschedule, cancel, or download a PDF pass anytime from 'My Appointments'."
            ),
            "links": [
                {"label": "Find a Doctor & Book", "url": url_for("doctors")},
                {"label": "Manage My Appointments", "url": url_for("patient_appointments") if session.get("role") == "patient" else url_for("index")}
            ]
        })

    if any(k in lower for k in ["record", "lab", "report", "prescription", "medicine", "download"]):
        return jsonify({
            "reply": (
                "You can view consultation history, download lab reports, upload outside medical documents (PDF/images), "
                "and print your prescriptions from the Medical Records and Prescriptions sections in your Patient Portal."
            ),
            "links": [
                {"label": "Open Medical Records", "url": url_for("patient_records") if session.get("role") == "patient" else url_for("index")},
                {"label": "View Prescriptions", "url": url_for("patient_prescriptions") if session.get("role") == "patient" else url_for("index")}
            ]
        })

    if any(k in lower for k in ["qr", "pass", "check-in", "checkin", "pdf"]):
        return jsonify({
            "reply": (
                "Confirmed appointments automatically receive a unique QR Appointment Pass and downloadable PDF confirmation slip. "
                "Open any confirmed appointment's Details page to show your QR pass at OPD reception."
            ),
            "links": [{"label": "View My Appointments", "url": url_for("patient_appointments") if session.get("role") == "patient" else url_for("index")}]
        })

    if any(k in lower for k in ["hour", "time", "open", "contact", "phone", "address", "location", "help", "helpline"]):
        return jsonify({
            "reply": (
                f"CarePoint OPD Hours: {HOSPITAL_INFO['opd_hours']}. "
                f"24/7 Helpline: {HOSPITAL_INFO['helpline']} | Email: {HOSPITAL_INFO['email']} | Location: {HOSPITAL_INFO['address']}."
            ),
            "links": [{"label": "Browse Doctors", "url": url_for("doctors")}]
        })

    if any(k in lower for k in ["profile", "blood", "password", "feedback", "rate", "notification"]):
        return jsonify({
            "reply": (
                "Use the left sidebar in your Patient Portal to update your Profile (blood group, DOB, emergency contact), "
                "check Notification Centre alerts, or submit Consultation Feedback."
            ),
            "links": [
                {"label": "My Profile", "url": url_for("patient_profile") if session.get("role") == "patient" else url_for("index")},
                {"label": "Notification Centre", "url": url_for("patient_notifications") if session.get("role") == "patient" else url_for("index")}
            ]
        })

    return jsonify({
        "reply": (
            "I can help you find hospital departments, check doctor booking procedures, explain QR Appointment Passes, "
            "share OPD hours & contact details, or navigate your Medical Records, Prescriptions, and Profile."
        ),
        "links": [
            {"label": "Find a Doctor", "url": url_for("doctors")},
            {"label": "My Appointments", "url": url_for("patient_appointments") if session.get("role") == "patient" else url_for("index")}
        ]
    })


@app.route("/book/<int:doctor_id>", methods=["GET", "POST"])
@login_required
@role_required("patient")
def book_appointment(doctor_id):
    doctor = query_db(
        """
        SELECT d.doctor_id, u.full_name, d.qualification,
               d.consultation_fee, d.experience_years, dep.department_name
        FROM doctors d
        JOIN users u ON u.user_id = d.user_id
        JOIN departments dep ON dep.department_id = d.department_id
        WHERE d.doctor_id = %s
        """,
        (doctor_id,),
        fetchone=True
    )

    if not doctor:
        abort(404)

    # Fetch doctor's upcoming availability dates for easy client selection
    availabilities = query_db(
        """
        SELECT available_date, start_time, end_time, slot_duration_mins
        FROM doctor_availability
        WHERE doctor_id = %s AND available_date >= CURDATE()
        ORDER BY available_date, start_time
        """,
        (doctor_id,)
    )

    if request.method == "POST":
        appointment_date = request.form.get("appointment_date", "")
        appointment_time = request.form.get("appointment_time", "")
        reason = request.form.get("reason", "").strip()

        if not reason or len(reason) < 3:
            flash("Please provide a brief reason for your consultation (at least 3 characters).", "warning")
            return render_template("book_appointment.html", doctor=doctor, availabilities=availabilities)

        try:
            selected_date = date.fromisoformat(appointment_date)
            # Support both HH:MM and HH:MM:SS
            if len(appointment_time) == 5:
                selected_time = datetime.strptime(appointment_time, "%H:%M").time()
            else:
                selected_time = datetime.strptime(appointment_time, "%H:%M:%S").time()

            if selected_date < date.today():
                flash("Please choose today or a future date.", "warning")
                return render_template("book_appointment.html", doctor=doctor, availabilities=availabilities)

        except ValueError:
            flash("Please enter a valid date and time.", "danger")
            return render_template("book_appointment.html", doctor=doctor, availabilities=availabilities)

        # 1. Check whether doctor is available at this time
        availability = query_db(
            """
            SELECT availability_id
            FROM doctor_availability
            WHERE doctor_id = %s
              AND available_date = %s
              AND start_time <= %s
              AND end_time > %s
            """,
            (doctor_id, selected_date, selected_time, selected_time),
            fetchone=True
        )

        if not availability:
            flash("The doctor is not scheduled to be available at that time slot. Please check available timings.", "warning")
            return render_template("book_appointment.html", doctor=doctor, availabilities=availabilities)

        # 2. Concurrency Conflict Prevention with InnoDB FOR UPDATE lock
        connection = get_db_connection()
        cursor = connection.cursor()

        try:
            # Lock the availability row
            cursor.execute(
                """
                SELECT availability_id
                FROM doctor_availability
                WHERE availability_id = %s
                FOR UPDATE
                """,
                (availability["availability_id"],)
            )

            # Check if this exact slot is occupied by an active appointment
            cursor.execute(
                """
                SELECT appointment_id
                FROM appointments
                WHERE doctor_id = %s
                  AND appointment_date = %s
                  AND appointment_time = %s
                  AND status IN ('pending', 'confirmed')
                FOR UPDATE
                """,
                (doctor_id, selected_date, selected_time)
            )

            if cursor.fetchone():
                connection.rollback()
                flash("This time slot has already been reserved by another patient. Please pick an alternative time.", "danger")
                return render_template("book_appointment.html", doctor=doctor, availabilities=availabilities)

            # Insert new appointment
            cursor.execute(
                """
                INSERT INTO appointments
                    (patient_id, doctor_id, appointment_date, appointment_time, reason, status)
                VALUES (%s, %s, %s, %s, %s, 'pending')
                """,
                (session["user_id"], doctor_id, selected_date, selected_time, reason)
            )
            new_appt_id = cursor.lastrowid
            connection.commit()

            # Calculate waiting time estimation & notify patient
            wait_info = calculate_estimated_wait(doctor_id, selected_date, selected_time)
            doc_disp = format_doctor_name(doctor["full_name"])
            create_notification(
                session["user_id"],
                "reminder",
                f"Appointment Requested with {doc_disp}",
                f"Your booking #CP-{new_appt_id:04d} for {format_date_display(selected_date)} at {format_time_display(selected_time)} is pending doctor confirmation.",
                url_for("patient_appointment_detail", appointment_id=new_appt_id)
            )
            flash(
                f"Appointment booked successfully! Current queue: {wait_info['patients_ahead']} ahead. "
                f"Estimated waiting delay: ~{wait_info['estimated_wait_mins']} minutes.",
                "success"
            )
            return redirect(url_for("patient_appointment_detail", appointment_id=new_appt_id))

        except Exception as e:
            connection.rollback()
            flash(f"Booking transaction failed: {e}", "danger")
        finally:
            cursor.close()
            connection.close()

    return render_template("book_appointment.html", doctor=doctor, availabilities=availabilities)


@app.route("/cancel/<int:appointment_id>", methods=["POST"])
@login_required
@role_required("patient")
def cancel_appointment(appointment_id):
    appt = query_db(
        """
        SELECT a.appointment_id, a.appointment_date, a.appointment_time, u.full_name AS doctor_name
        FROM appointments a
        JOIN doctors d ON d.doctor_id = a.doctor_id
        JOIN users u ON u.user_id = d.user_id
        WHERE a.appointment_id = %s AND a.patient_id = %s
        """,
        (appointment_id, session["user_id"]),
        fetchone=True
    )

    connection = get_db_connection()
    cursor = connection.cursor()
    try:
        cursor.execute(
            """
            UPDATE appointments
            SET status = 'cancelled', updated_at = CURRENT_TIMESTAMP
            WHERE appointment_id = %s
              AND patient_id = %s
              AND status IN ('pending', 'confirmed')
              AND appointment_date >= CURDATE()
            """,
            (appointment_id, session["user_id"])
        )
        connection.commit()

        if cursor.rowcount:
            if appt:
                create_notification(
                    session["user_id"],
                    "cancellation",
                    f"Appointment Cancelled (#CP-{appointment_id:04d})",
                    f"Your appointment with {format_doctor_name(appt['doctor_name'])} on {format_date_display(appt['appointment_date'])} has been cancelled.",
                    url_for("patient_appointments")
                )
            flash("Appointment has been successfully cancelled.", "info")
        else:
            flash("Appointment could not be cancelled (it may have already passed or been completed).", "warning")
    finally:
        cursor.close()
        connection.close()

    return redirect(request.referrer or url_for("patient_dashboard"))


# ==========================================================
# Doctor Dashboard & Availability Management (Phase 10 Feature #2)
# ==========================================================
@app.route("/doctor")
@login_required
@role_required("doctor")
def doctor_dashboard():
    doctor = query_db(
        """
        SELECT d.doctor_id, u.full_name, dep.department_name
        FROM doctors d
        JOIN users u ON u.user_id = d.user_id
        JOIN departments dep ON dep.department_id = d.department_id
        WHERE d.user_id = %s
        """,
        (session["user_id"],),
        fetchone=True
    )

    if not doctor:
        abort(403)

    appointments = query_db(
        """
        SELECT a.appointment_id, a.appointment_date, a.appointment_time,
               a.reason, a.status, p.full_name AS patient_name, p.phone AS patient_phone
        FROM appointments a
        JOIN users p ON p.user_id = a.patient_id
        WHERE a.doctor_id = %s
        ORDER BY a.appointment_date, a.appointment_time
        """,
        (doctor["doctor_id"],)
    )

    availabilities = query_db(
        """
        SELECT availability_id, available_date, start_time, end_time, slot_duration_mins
        FROM doctor_availability
        WHERE doctor_id = %s AND available_date >= CURDATE()
        ORDER BY available_date, start_time
        """,
        (doctor["doctor_id"],)
    )

    # Doctor KPIs
    pending_count = sum(1 for a in appointments if a["status"] == "pending")
    confirmed_count = sum(1 for a in appointments if a["status"] == "confirmed")
    completed_count = sum(1 for a in appointments if a["status"] == "completed")

    medicines_list = query_db("SELECT medicine_id, name, quantity FROM medicines WHERE quantity > 0 ORDER BY name")

    return render_template(
        "doctor_dashboard.html",
        doctor=doctor,
        appointments=appointments,
        availabilities=availabilities,
        medicines_list=medicines_list,
        metrics={
            "pending": pending_count,
            "confirmed": confirmed_count,
            "completed": completed_count,
            "total": len(appointments)
        }
    )


@app.route("/doctor/appointment/<int:appointment_id>", methods=["POST"])
@login_required
@role_required("doctor")
def update_appointment(appointment_id):
    new_status = request.form.get("status", "")
    consultation_notes = request.form.get("consultation_notes", "").strip()
    if new_status not in ("confirmed", "rejected", "completed"):
        abort(400)

    doctor = query_db(
        """
        SELECT d.doctor_id, u.full_name AS doctor_name
        FROM doctors d
        JOIN users u ON u.user_id = d.user_id
        WHERE d.user_id = %s
        """,
        (session["user_id"],),
        fetchone=True
    )

    if not doctor:
        abort(403)

    appt = query_db(
        "SELECT * FROM appointments WHERE appointment_id = %s AND doctor_id = %s",
        (appointment_id, doctor["doctor_id"]),
        fetchone=True
    )
    if not appt:
        abort(404)

    qr_token = appt.get("qr_token")
    if new_status == "confirmed" and not qr_token:
        qr_token = generate_qr_token(appointment_id)

    notes_to_save = consultation_notes if consultation_notes else appt.get("consultation_notes")

    query_db(
        """
        UPDATE appointments
        SET status = %s,
            qr_token = %s,
            consultation_notes = %s,
            updated_at = CURRENT_TIMESTAMP
        WHERE appointment_id = %s
          AND doctor_id = %s
          AND status IN ('pending', 'confirmed')
        """,
        (new_status, qr_token, notes_to_save, appointment_id, doctor["doctor_id"]),
        commit=True
    )

    doc_disp = format_doctor_name(doctor["doctor_name"])
    date_disp = format_date_display(appt["appointment_date"])
    time_disp = format_time_display(appt["appointment_time"])

    if new_status == "confirmed":
        create_notification(
            appt["patient_id"],
            "confirmation",
            f"Appointment Confirmed with {doc_disp}",
            f"Your consultation #CP-{appointment_id:04d} on {date_disp} at {time_disp} is confirmed. Your QR Appointment Pass is ready.",
            url_for("patient_appointment_detail", appointment_id=appointment_id)
        )
    elif new_status == "rejected":
        create_notification(
            appt["patient_id"],
            "cancellation",
            f"Appointment Declined (#CP-{appointment_id:04d})",
            f"{doc_disp} could not accommodate the {date_disp} {time_disp} slot. Please book another time.",
            url_for("doctors")
        )
    elif new_status == "completed":
        create_notification(
            appt["patient_id"],
            "schedule_change",
            f"Consultation Completed (#CP-{appointment_id:04d})",
            f"Your visit with {doc_disp} on {date_disp} is complete. Review notes, prescriptions, or submit feedback.",
            url_for("patient_appointment_detail", appointment_id=appointment_id)
        )

    flash(f"Appointment status updated to '{new_status}'.", "success")
    return redirect(url_for("doctor_dashboard"))


@app.route("/doctor/prescribe/<int:appointment_id>", methods=["POST"])
@login_required
@role_required("doctor")
def prescribe_medicine(appointment_id):
    doctor = query_db("SELECT doctor_id FROM doctors WHERE user_id = %s", (session["user_id"],), fetchone=True)
    if not doctor:
        abort(403)

    appt = query_db("SELECT * FROM appointments WHERE appointment_id = %s AND doctor_id = %s", (appointment_id, doctor["doctor_id"]), fetchone=True)
    if not appt:
        abort(404)

    med_id_val = request.form.get("medicine_id", "").strip()
    custom_name = request.form.get("medicine_name", "").strip()
    qty_str = request.form.get("quantity", "1").strip()
    unit_type = request.form.get("unit_type", "Tablets").strip()
    dosage = request.form.get("dosage", "1 Tablet twice daily").strip()
    duration = request.form.get("duration_days", "5").strip()
    instructions = request.form.get("instructions", "Take after meals").strip()

    try:
        qty = max(1, int(qty_str))
        dur_days = max(1, int(duration))
    except ValueError:
        flash("Invalid quantity or duration.", "danger")
        return redirect(url_for("doctor_dashboard"))

    med_name = custom_name
    medicine_id = None
    if med_id_val.isdigit():
        medicine_id = int(med_id_val)
        med_row = query_db("SELECT name, quantity FROM medicines WHERE medicine_id = %s", (medicine_id,), fetchone=True)
        if med_row:
            med_name = med_row["name"]
            # Deduct from pharmacy stock
            if med_row["quantity"] >= qty:
                query_db("UPDATE medicines SET quantity = quantity - %s WHERE medicine_id = %s", (qty, medicine_id), commit=True)
                query_db("""
                    INSERT INTO medicine_transactions (medicine_id, transaction_type, quantity, reason, performed_by)
                    VALUES (%s, 'OUT', %s, %s, %s)
                """, (medicine_id, qty, f"Dispensed for Patient Appointment #{appointment_id}", session.get("full_name", "Doctor")), commit=True)

    if not med_name:
        flash("Medicine name is required.", "danger")
        return redirect(url_for("doctor_dashboard"))

    query_db("""
        INSERT INTO prescriptions
            (appointment_id, patient_id, doctor_id, medicine_id, medicine_name,
             quantity, unit_type, dosage, duration_days, instructions, dispense_status)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'Provided / Dispensed')
    """, (appointment_id, appt["patient_id"], doctor["doctor_id"], medicine_id, med_name, qty, unit_type, dosage, dur_days, instructions), commit=True)

    create_notification(
        appt["patient_id"],
        "schedule_change",
        f"New Prescription Added: {med_name}",
        f"{qty} {unit_type} ({dosage}) added for Appointment #CP-{appointment_id:04d}.",
        url_for("patient_prescriptions")
    )

    flash(f"Provided {qty} {unit_type} of '{med_name}' for patient appointment.", "success")
    return redirect(url_for("doctor_dashboard"))


@app.route("/patient/prescription/<int:appointment_id>")
@login_required
def view_patient_prescription(appointment_id):
    appt = query_db("""
        SELECT a.*, p.full_name AS patient_name, p.email AS patient_email, p.phone AS patient_phone,
               p.blood_group, p.date_of_birth,
               duser.full_name AS doctor_name, d.qualification, dep.department_name
        FROM appointments a
        JOIN users p ON p.user_id = a.patient_id
        JOIN doctors d ON d.doctor_id = a.doctor_id
        JOIN users duser ON duser.user_id = d.user_id
        JOIN departments dep ON dep.department_id = d.department_id
        WHERE a.appointment_id = %s
    """, (appointment_id,), fetchone=True)

    if not appt:
        abort(404)

    if session.get("role") == "patient" and appt["patient_id"] != session.get("user_id"):
        abort(403)

    appt_dict = dict(appt)
    appt_dict["doctor_display_name"] = format_doctor_name(appt["doctor_name"])
    appt_dict["formatted_date"] = format_date_display(appt["appointment_date"])
    appt_dict["formatted_time"] = format_time_display(appt["appointment_time"])

    meds = query_db("""
        SELECT * FROM prescriptions
        WHERE appointment_id = %s
        ORDER BY prescription_id ASC
    """, (appointment_id,))

    total_tablets = sum(m["quantity"] for m in meds)

    return render_template(
        "prescription_slip.html",
        appt=appt_dict,
        meds=meds,
        total_tablets=total_tablets,
        today=date.today().isoformat()
    )



@app.route("/doctor/availability/add", methods=["POST"])
@login_required
@role_required("doctor")
def add_availability():
    doctor = query_db(
        "SELECT doctor_id FROM doctors WHERE user_id = %s",
        (session["user_id"],),
        fetchone=True
    )
    if not doctor:
        abort(403)

    available_date = request.form.get("available_date", "")
    start_time = request.form.get("start_time", "")
    end_time = request.form.get("end_time", "")
    slot_duration = request.form.get("slot_duration", "15")

    try:
        d = date.fromisoformat(available_date)
        st = datetime.strptime(start_time, "%H:%M").time()
        et = datetime.strptime(end_time, "%H:%M").time()

        if d < date.today():
            flash("Availability date cannot be in the past.", "warning")
            return redirect(url_for("doctor_dashboard"))

        if et <= st:
            flash("End time must be later than start time.", "warning")
            return redirect(url_for("doctor_dashboard"))

        duration = int(slot_duration) if slot_duration.isdigit() and int(slot_duration) > 0 else 15

        query_db(
            """
            INSERT INTO doctor_availability (doctor_id, available_date, start_time, end_time, slot_duration_mins)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (doctor["doctor_id"], d, st, et, duration),
            commit=True
        )
        flash("New availability schedule successfully created!", "success")
    except ValueError as e:
        flash(f"Invalid date or time entered: {e}", "danger")

    return redirect(url_for("doctor_dashboard"))


@app.route("/doctor/availability/delete/<int:availability_id>", methods=["POST"])
@login_required
@role_required("doctor")
def delete_availability(availability_id):
    doctor = query_db("SELECT doctor_id FROM doctors WHERE user_id = %s", (session["user_id"],), fetchone=True)
    if not doctor:
        abort(403)

    query_db(
        "DELETE FROM doctor_availability WHERE availability_id = %s AND doctor_id = %s",
        (availability_id, doctor["doctor_id"]),
        commit=True
    )
    flash("Availability schedule deleted.", "info")
    return redirect(url_for("doctor_dashboard"))


# ==========================================================
# Admin Dashboard & Management (Phase 10 Feature #5)
# ==========================================================
@app.route("/admin")
@login_required
@role_required("admin")
def admin_dashboard():
    stats = {
        "patients": query_db("SELECT COUNT(*) AS total FROM users WHERE role = 'patient'", fetchone=True)["total"],
        "doctors": query_db("SELECT COUNT(*) AS total FROM doctors", fetchone=True)["total"],
        "appointments": query_db("SELECT COUNT(*) AS total FROM appointments", fetchone=True)["total"],
        "pending": query_db("SELECT COUNT(*) AS total FROM appointments WHERE status = 'pending'", fetchone=True)["total"],
        "departments": query_db("SELECT COUNT(*) AS total FROM departments", fetchone=True)["total"]
    }

    appointments = query_db(
        """
        SELECT a.appointment_id, a.appointment_date, a.appointment_time,
               a.status, a.reason, p.full_name AS patient_name,
               duser.full_name AS doctor_name, dep.department_name
        FROM appointments a
        JOIN users p ON p.user_id = a.patient_id
        JOIN doctors d ON d.doctor_id = a.doctor_id
        JOIN users duser ON duser.user_id = d.user_id
        JOIN departments dep ON dep.department_id = d.department_id
        ORDER BY a.appointment_date DESC, a.appointment_time DESC
        """
    )

    departments = query_db("SELECT * FROM departments ORDER BY department_name")

    doctors_list = query_db(
        """
        SELECT d.doctor_id, u.full_name, u.email, d.qualification,
               d.consultation_fee, dep.department_name
        FROM doctors d
        JOIN users u ON u.user_id = d.user_id
        JOIN departments dep ON dep.department_id = d.department_id
        ORDER BY u.full_name
        """
    )

    return render_template(
        "admin_dashboard.html",
        stats=stats,
        appointments=appointments,
        departments=departments,
        doctors=doctors_list
    )


@app.route("/admin/department/add", methods=["POST"])
@login_required
@role_required("admin")
def add_department():
    name = request.form.get("department_name", "").strip()
    description = request.form.get("description", "").strip()

    if not name:
        flash("Department name is required.", "danger")
    else:
        try:
            query_db(
                "INSERT INTO departments (department_name, description) VALUES (%s, %s)",
                (name, description or None),
                commit=True
            )
            flash(f"Department '{name}' added successfully.", "success")
        except Exception as e:
            flash(f"Failed to add department: {e}", "danger")

    return redirect(url_for("admin_dashboard"))


# ==========================================================
# Real-time API for Waiting Time & Slots (Bonus Innovation)
# ==========================================================
@app.route("/api/doctor-slots/<int:doctor_id>")
def get_doctor_slots(doctor_id):
    date_str = request.args.get("date", "")
    if not date_str:
        return jsonify({"error": "Date is required"}), 400

    try:
        selected_date = date.fromisoformat(date_str)
    except ValueError:
        return jsonify({"error": "Invalid date"}), 400

    availabilities = query_db(
        """
        SELECT start_time, end_time, slot_duration_mins
        FROM doctor_availability
        WHERE doctor_id = %s AND available_date = %s
        """,
        (doctor_id, selected_date)
    )

    booked_appointments = query_db(
        """
        SELECT appointment_time
        FROM appointments
        WHERE doctor_id = %s AND appointment_date = %s AND status IN ('pending', 'confirmed')
        """,
        (doctor_id, selected_date)
    )
    booked_times = {str(b["appointment_time"])[:5] for b in booked_appointments}

    slots = []
    for avail in availabilities:
        raw_st = str(avail["start_time"]).strip()
        raw_et = str(avail["end_time"]).strip()
        st_fmt = "%H:%M:%S" if len(raw_st) >= 8 else "%H:%M"
        et_fmt = "%H:%M:%S" if len(raw_et) >= 8 else "%H:%M"
        st = datetime.strptime(raw_st[:8] if len(raw_st) >= 8 else raw_st, st_fmt)
        et = datetime.strptime(raw_et[:8] if len(raw_et) >= 8 else raw_et, et_fmt)
        duration = timedelta(minutes=avail["slot_duration_mins"] or 15)

        curr = st
        while curr + duration <= et:
            t_str = curr.strftime("%H:%M")
            wait_info = calculate_estimated_wait(doctor_id, selected_date, t_str + ":00")
            slots.append({
                "time": t_str,
                "is_booked": t_str in booked_times,
                "patients_ahead": wait_info["patients_ahead"],
                "estimated_wait_mins": wait_info["estimated_wait_mins"]
            })
            curr += duration

    return jsonify({"slots": slots})


# ==========================================================
# MODULE 1: Medicine Stock Tracker
# ==========================================================
@app.route("/medicines")
@login_required
def medicines():
    today = date.today()
    today_str = today.isoformat()
    nearing_str = (today + timedelta(days=30)).isoformat()

    search_query = request.args.get("q", "").strip()
    category_filter = request.args.get("category", "").strip()
    status_filter = request.args.get("status", "").strip()

    sql = """
        SELECT medicine_id, name, generic_name, category, batch_number,
               quantity, min_threshold, unit_price, expiry_date,
               manufacturer, storage_location, created_at
        FROM medicines
        WHERE 1=1
    """
    params = []

    if search_query:
        sql += " AND (name LIKE %s OR generic_name LIKE %s OR batch_number LIKE %s OR manufacturer LIKE %s)"
        pat = f"%{search_query}%"
        params.extend([pat, pat, pat, pat])

    if category_filter:
        sql += " AND category = %s"
        params.append(category_filter)

    sql += " ORDER BY name ASC"

    raw_medicines = query_db(sql, tuple(params))

    # Enrich with dynamic status flags
    enriched = []
    low_stock_count = 0
    nearing_expiry_count = 0
    expired_count = 0
    total_valuation = 0.0

    for m in raw_medicines:
        m_dict = dict(m)
        exp_str = str(m["expiry_date"])[:10]
        m_dict["expiry_date_str"] = exp_str
        qty = int(m["quantity"])
        threshold = int(m["min_threshold"])
        price = float(m["unit_price"])

        is_expired = exp_str < today_str
        is_nearing = (exp_str >= today_str) and (exp_str <= nearing_str)
        is_low = qty <= threshold

        if is_expired:
            m_dict["status_badge"] = "expired"
            m_dict["status_label"] = "Expired"
            expired_count += 1
        elif is_nearing and is_low:
            m_dict["status_badge"] = "critical"
            m_dict["status_label"] = "Low Stock & Nearing Expiry"
            nearing_expiry_count += 1
            low_stock_count += 1
        elif is_nearing:
            m_dict["status_badge"] = "nearing_expiry"
            m_dict["status_label"] = "Nearing Expiry (<30d)"
            nearing_expiry_count += 1
        elif is_low:
            m_dict["status_badge"] = "low_stock"
            m_dict["status_label"] = "Low Stock"
            low_stock_count += 1
        else:
            m_dict["status_badge"] = "healthy"
            m_dict["status_label"] = "Optimal Stock"

        m_dict["item_valuation"] = round(qty * price, 2)
        total_valuation += m_dict["item_valuation"]

        # Filter by status if requested
        if status_filter:
            if status_filter == "low_stock" and not is_low:
                continue
            if status_filter == "nearing_expiry" and not is_nearing:
                continue
            if status_filter == "expired" and not is_expired:
                continue
            if status_filter == "healthy" and (is_expired or is_nearing or is_low):
                continue

        enriched.append(m_dict)

    # Categories for filter dropdown
    categories = query_db("SELECT DISTINCT category FROM medicines ORDER BY category")

    # Recent inventory transactions
    transactions = query_db("""
        SELECT t.transaction_id, t.transaction_type, t.quantity, t.reason,
               t.performed_by, t.created_at, m.name AS medicine_name, m.batch_number
        FROM medicine_transactions t
        JOIN medicines m ON m.medicine_id = t.medicine_id
        ORDER BY t.created_at DESC
        LIMIT 20
    """)

    return render_template(
        "medicines.html",
        medicines=enriched,
        categories=categories,
        transactions=transactions,
        stats={
            "total_items": len(raw_medicines),
            "low_stock": low_stock_count,
            "nearing_expiry": nearing_expiry_count,
            "expired": expired_count,
            "total_valuation": round(total_valuation, 2)
        },
        selected_category=category_filter,
        selected_status=status_filter,
        search_query=search_query,
        today=today_str
    )


@app.route("/medicines/add", methods=["POST"])
@login_required
@role_required("admin", "doctor")
def add_medicine():
    name = request.form.get("name", "").strip()
    generic_name = request.form.get("generic_name", "").strip()
    category = request.form.get("category", "").strip()
    batch_number = request.form.get("batch_number", "").strip().upper()
    quantity = request.form.get("quantity", "0").strip()
    min_threshold = request.form.get("min_threshold", "10").strip()
    unit_price = request.form.get("unit_price", "0.0").strip()
    expiry_date = request.form.get("expiry_date", "").strip()
    manufacturer = request.form.get("manufacturer", "").strip()
    storage_location = request.form.get("storage_location", "").strip()

    if not name or not batch_number or not category or not expiry_date:
        flash("Medicine name, batch number, category, and expiry date are required.", "danger")
        return redirect(url_for("medicines"))

    try:
        qty = max(0, int(quantity))
        threshold = max(1, int(min_threshold))
        price = max(0.0, float(unit_price))
        exp = date.fromisoformat(expiry_date)
    except ValueError:
        flash("Invalid numbers or date format entered.", "danger")
        return redirect(url_for("medicines"))

    # Check for duplicate batch number
    existing = query_db("SELECT medicine_id FROM medicines WHERE batch_number = %s", (batch_number,), fetchone=True)
    if existing:
        flash(f"A medicine batch with number '{batch_number}' already exists.", "warning")
        return redirect(url_for("medicines"))

    med_id = query_db("""
        INSERT INTO medicines
            (name, generic_name, category, batch_number, quantity, min_threshold, unit_price, expiry_date, manufacturer, storage_location)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    """, (name, generic_name or None, category, batch_number, qty, threshold, price, exp, manufacturer or None, storage_location or None), commit=True)

    # Log initial stock transaction
    if qty > 0:
        performer = session.get("full_name", "Staff Pharmacist")
        query_db("""
            INSERT INTO medicine_transactions (medicine_id, transaction_type, quantity, reason, performed_by)
            VALUES (%s, 'IN', %s, 'Initial batch entry into pharmacy inventory', %s)
        """, (med_id, qty, performer), commit=True)

    flash(f"Medicine '{name}' (Batch: {batch_number}) added successfully!", "success")
    return redirect(url_for("medicines"))


@app.route("/medicines/update/<int:medicine_id>", methods=["POST"])
@login_required
@role_required("admin", "doctor")
def update_medicine(medicine_id):
    name = request.form.get("name", "").strip()
    generic_name = request.form.get("generic_name", "").strip()
    category = request.form.get("category", "").strip()
    min_threshold = request.form.get("min_threshold", "10").strip()
    unit_price = request.form.get("unit_price", "0.0").strip()
    expiry_date = request.form.get("expiry_date", "").strip()
    manufacturer = request.form.get("manufacturer", "").strip()
    storage_location = request.form.get("storage_location", "").strip()

    if not name or not category or not expiry_date:
        flash("Please fill in all mandatory medicine fields.", "danger")
        return redirect(url_for("medicines"))

    try:
        threshold = max(1, int(min_threshold))
        price = max(0.0, float(unit_price))
        exp = date.fromisoformat(expiry_date)
    except ValueError:
        flash("Invalid price, threshold, or expiry date.", "danger")
        return redirect(url_for("medicines"))

    query_db("""
        UPDATE medicines
        SET name = %s, generic_name = %s, category = %s, min_threshold = %s,
            unit_price = %s, expiry_date = %s, manufacturer = %s, storage_location = %s
        WHERE medicine_id = %s
    """, (name, generic_name or None, category, threshold, price, exp, manufacturer or None, storage_location or None, medicine_id), commit=True)

    flash(f"Medicine '{name}' updated successfully.", "success")
    return redirect(url_for("medicines"))


@app.route("/medicines/stock-action/<int:medicine_id>", methods=["POST"])
@login_required
@role_required("admin", "doctor")
def stock_action_medicine(medicine_id):
    action_type = request.form.get("action_type", "").strip()
    qty_str = request.form.get("quantity", "0").strip()
    reason = request.form.get("reason", "").strip()

    med = query_db("SELECT name, quantity, batch_number FROM medicines WHERE medicine_id = %s", (medicine_id,), fetchone=True)
    if not med:
        flash("Medicine not found.", "danger")
        return redirect(url_for("medicines"))

    try:
        delta_qty = int(qty_str)
        if delta_qty <= 0:
            flash("Quantity must be a positive number.", "warning")
            return redirect(url_for("medicines"))
    except ValueError:
        flash("Invalid quantity.", "danger")
        return redirect(url_for("medicines"))

    performer = session.get("full_name", "Staff Pharmacist")

    if action_type == "IN":
        query_db("UPDATE medicines SET quantity = quantity + %s WHERE medicine_id = %s", (delta_qty, medicine_id), commit=True)
        query_db("""
            INSERT INTO medicine_transactions (medicine_id, transaction_type, quantity, reason, performed_by)
            VALUES (%s, 'IN', %s, %s, %s)
        """, (medicine_id, delta_qty, reason or "Restocked supply consignment", performer), commit=True)
        flash(f"Successfully added +{delta_qty} units of '{med['name']}'.", "success")

    elif action_type == "OUT":
        if delta_qty > med["quantity"]:
            flash(f"Cannot dispense {delta_qty} units; only {med['quantity']} units in stock.", "danger")
            return redirect(url_for("medicines"))
        query_db("UPDATE medicines SET quantity = quantity - %s WHERE medicine_id = %s", (delta_qty, medicine_id), commit=True)
        query_db("""
            INSERT INTO medicine_transactions (medicine_id, transaction_type, quantity, reason, performed_by)
            VALUES (%s, 'OUT', %s, %s, %s)
        """, (medicine_id, delta_qty, reason or "Dispensed to patient / ward", performer), commit=True)
        flash(f"Successfully dispensed {delta_qty} units of '{med['name']}'.", "info")

    elif action_type == "DISPOSE_EXPIRED":
        if delta_qty > med["quantity"]:
            delta_qty = med["quantity"]
        query_db("UPDATE medicines SET quantity = quantity - %s WHERE medicine_id = %s", (delta_qty, medicine_id), commit=True)
        query_db("""
            INSERT INTO medicine_transactions (medicine_id, transaction_type, quantity, reason, performed_by)
            VALUES (%s, 'OUT', %s, %s, %s)
        """, (medicine_id, delta_qty, reason or "Disposed / quarantined expired batch", performer), commit=True)
        flash(f"Quarantined/Disposed {delta_qty} expired units of '{med['name']}'.", "warning")

    return redirect(url_for("medicines"))


@app.route("/medicines/delete/<int:medicine_id>", methods=["POST"])
@login_required
@role_required("admin")
def delete_medicine(medicine_id):
    med = query_db("SELECT name, batch_number FROM medicines WHERE medicine_id = %s", (medicine_id,), fetchone=True)
    if med:
        query_db("DELETE FROM medicine_transactions WHERE medicine_id = %s", (medicine_id,), commit=True)
        query_db("DELETE FROM medicines WHERE medicine_id = %s", (medicine_id,), commit=True)
        flash(f"Medicine '{med['name']}' (Batch {med['batch_number']}) deleted from inventory.", "info")
    return redirect(url_for("medicines"))


@app.route("/medicines/export-report")
@login_required
def export_medicines_report():
    today = date.today().isoformat()
    meds = query_db("SELECT * FROM medicines ORDER BY category, name")

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "Medicine ID", "Product Name", "Generic Formula", "Category", "Batch Number",
        "Quantity in Stock", "Min Threshold", "Unit Price (INR)", "Total Valuation (INR)",
        "Expiry Date", "Manufacturer", "Storage Location", "Stock Status"
    ])

    for m in meds:
        exp = str(m["expiry_date"])[:10]
        qty = int(m["quantity"])
        thresh = int(m["min_threshold"])
        is_exp = exp < today
        is_low = qty <= thresh

        status = "Optimal"
        if is_exp:
            status = "EXPIRED"
        elif is_low:
            status = "LOW STOCK"

        writer.writerow([
            m["medicine_id"], m["name"], m["generic_name"] or "", m["category"],
            m["batch_number"], qty, thresh, m["unit_price"],
            round(qty * float(m["unit_price"]), 2), exp,
            m["manufacturer"] or "", m["storage_location"] or "", status
        ])

    csv_data = output.getvalue()
    return Response(
        csv_data,
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename=carepoint_medicine_inventory_{today}.csv"}
    )


# ==========================================================
# MODULE 2: AI Bed Allocation & Emergency Capacity
# ==========================================================
@app.route("/beds")
@login_required
def hospital_beds_view():
    beds = query_db("""
        SELECT b.bed_id, b.bed_number, b.ward_type, b.daily_charge, b.status, b.floor,
               a.admission_id, a.patient_name, a.diagnosis, a.admission_date,
               a.predicted_discharge_date, a.severity_score, a.department
        FROM hospital_beds b
        LEFT JOIN patient_admissions a ON a.bed_id = b.bed_id AND a.status = 'admitted'
        ORDER BY b.ward_type, b.bed_number
    """)

    # Group by Ward
    wards = {}
    for bed in beds:
        w = bed["ward_type"]
        if w not in wards:
            wards[w] = []
        b_dict = dict(bed)
        if b_dict.get("predicted_discharge_date"):
            b_dict["predicted_discharge_str"] = str(b_dict["predicted_discharge_date"])[:10]
        wards[w].append(b_dict)

    total_beds = len(beds)
    occupied_beds = sum(1 for b in beds if b["status"] == "occupied")
    available_beds = sum(1 for b in beds if b["status"] == "available")
    maintenance_beds = sum(1 for b in beds if b["status"] in ("maintenance", "reserved"))

    occupancy_pct = round((occupied_beds / total_beds) * 100, 1) if total_beds > 0 else 0

    # Emergency & Critical Care Surge Risk
    er_icu_beds = [b for b in beds if b["ward_type"] in ("Emergency", "ICU", "CCU")]
    er_icu_occ = sum(1 for b in er_icu_beds if b["status"] == "occupied")
    er_icu_pct = round((er_icu_occ / len(er_icu_beds)) * 100, 1) if er_icu_beds else 0

    if er_icu_pct >= 85:
        surge_level = "CRITICAL SURGE"
        surge_badge = "danger"
        surge_desc = "Code Amber/Red Alert: Emergency & ICU capacity severely constrained. Expedite pending discharges immediately."
    elif er_icu_pct >= 65:
        surge_level = "ELEVATED CENSUS"
        surge_badge = "warning"
        surge_desc = "Moderate Emergency intake demand. Monitor patient bed turns and incoming ambulance transfers."
    else:
        surge_level = "NORMAL CAPACITY"
        surge_badge = "success"
        surge_desc = "Optimal emergency headroom. Beds readily accessible for urgent admissions."

    return render_template(
        "beds.html",
        wards=wards,
        stats={
            "total": total_beds,
            "occupied": occupied_beds,
            "available": available_beds,
            "maintenance": maintenance_beds,
            "occupancy_pct": occupancy_pct,
            "er_icu_total": len(er_icu_beds),
            "er_icu_occupied": er_icu_occ,
            "er_icu_pct": er_icu_pct,
            "surge_level": surge_level,
            "surge_badge": surge_badge,
            "surge_desc": surge_desc
        }
    )


@app.route("/beds/add", methods=["POST"])
@login_required
@role_required("admin")
def add_hospital_bed():
    bed_number = request.form.get("bed_number", "").strip().upper()
    ward_type = request.form.get("ward_type", "").strip()
    floor = request.form.get("floor", "1st Floor").strip()
    daily_charge = request.form.get("daily_charge", "1500.0").strip()

    if not bed_number or not ward_type:
        flash("Bed number and ward type are required.", "danger")
        return redirect(url_for("hospital_beds_view"))

    try:
        charge = float(daily_charge)
    except ValueError:
        charge = 1500.0

    existing = query_db("SELECT bed_id FROM hospital_beds WHERE bed_number = %s", (bed_number,), fetchone=True)
    if existing:
        flash(f"Bed number '{bed_number}' already exists.", "warning")
        return redirect(url_for("hospital_beds_view"))

    query_db("""
        INSERT INTO hospital_beds (bed_number, ward_type, floor, daily_charge, status)
        VALUES (%s, %s, %s, %s, 'available')
    """, (bed_number, ward_type, floor, charge), commit=True)

    flash(f"Bed '{bed_number}' added to {ward_type} ward.", "success")
    return redirect(url_for("hospital_beds_view"))


@app.route("/beds/update-status/<int:bed_id>", methods=["POST"])
@login_required
@role_required("admin", "doctor")
def update_bed_status(bed_id):
    new_status = request.form.get("status", "").strip()
    if new_status not in ("available", "maintenance", "reserved"):
        flash("Invalid bed status.", "danger")
        return redirect(url_for("hospital_beds_view"))

    # Cannot set to available if currently occupied by an active patient
    active_patient = query_db("SELECT admission_id FROM patient_admissions WHERE bed_id = %s AND status = 'admitted'", (bed_id,), fetchone=True)
    if active_patient and new_status != "occupied":
        flash("Cannot modify status of an occupied bed. Please discharge or transfer the patient first.", "warning")
        return redirect(url_for("hospital_beds_view"))

    query_db("UPDATE hospital_beds SET status = %s WHERE bed_id = %s", (new_status, bed_id), commit=True)
    flash(f"Bed status updated to '{new_status}'.", "info")
    return redirect(url_for("hospital_beds_view"))


@app.route("/api/recommend-bed", methods=["POST"])
def api_recommend_bed():
    data = request.get_json() or {}
    age = int(data.get("age", 45))
    severity = int(data.get("severity", 2))
    admission_type = data.get("admission_type", "Emergency")
    department = data.get("department", "General Medicine")

    available_beds = query_db("""
        SELECT bed_id, bed_number, ward_type, floor, daily_charge
        FROM hospital_beds
        WHERE status = 'available'
    """)

    recommendations = []
    for b in available_beds:
        score = 60
        reasons = []
        w = b["ward_type"]

        if age <= 14:
            if w == "Pediatric":
                score += 35
                reasons.append("Specialized pediatric clinical environment")
            else:
                score -= 15

        if severity == 4:
            if w == "ICU":
                score += 38
                reasons.append("Level-3 intensive telemetry & ventilator capability")
            elif w in ("CCU", "Emergency"):
                score += 26
                reasons.append("High-dependency acute monitor")
            else:
                score -= 25
                reasons.append("General ward unsuitable for critical grade 4 severity")
        elif severity == 3:
            if department == "Cardiology" and w in ("CCU", "ICU"):
                score += 36
                reasons.append("Specialized cardiac continuous telemetry & hemodynamics")
            elif w in ("Emergency", "ICU", "CCU"):
                score += 25
                reasons.append("High-dependency acute observation")
            elif w == "General Ward":
                score += 5
        elif severity in (1, 2):
            if w in ("General Ward", "Pediatric"):
                score += 32
                reasons.append("Optimal step-down and standard inpatient recovery environment")
            elif w in ("ICU", "CCU"):
                score -= 30
                reasons.append("Over-triaging: Preserves critical beds for acute trauma")

        if department in ("General Surgery", "Orthopedics") and w == "Surgery":
            score += 24
            reasons.append("Post-operative recovery & dressing sterile suite")

        final_score = max(20, min(99, score))
        recommendations.append({
            "bed_id": b["bed_id"],
            "bed_number": b["bed_number"],
            "ward_type": b["ward_type"],
            "floor": b["floor"],
            "daily_charge": float(b["daily_charge"]),
            "match_score": final_score,
            "reasons": reasons
        })

    recommendations.sort(key=lambda x: x["match_score"], reverse=True)

    today_str = date.today().isoformat()
    tomorrow_str = (date.today() + timedelta(days=1)).isoformat()
    upcoming_discharges = query_db("""
        SELECT COUNT(*) AS total
        FROM patient_admissions
        WHERE status = 'admitted' AND predicted_discharge_date IN (%s, %s)
    """, (today_str, tomorrow_str), fetchone=True)["total"]

    er_total = query_db("SELECT COUNT(*) AS c FROM hospital_beds WHERE ward_type IN ('Emergency', 'ICU', 'CCU')", fetchone=True)["c"]
    er_occ = query_db("SELECT COUNT(*) AS c FROM hospital_beds WHERE ward_type IN ('Emergency', 'ICU', 'CCU') AND status = 'occupied'", fetchone=True)["c"]
    er_headroom = er_total - er_occ

    surge_status = "NORMAL CAPACITY"
    if er_headroom <= 1:
        surge_status = "CRITICAL SURGE"
    elif er_headroom <= 3:
        surge_status = "ELEVATED CENSUS"

    return jsonify({
        "recommendations": recommendations[:6],
        "total_available": len(available_beds),
        "surge_headroom": er_headroom,
        "upcoming_24h_discharges": upcoming_discharges,
        "surge_status": surge_status
    })



# ==========================================================
# MODULE 3: AI Patient Discharge Prediction & Inpatient Stay
# ==========================================================
@app.route("/admissions")
@login_required
def admissions_view():
    today = date.today()
    today_str = today.isoformat()

    active_admissions = query_db("""
        SELECT a.admission_id, a.patient_name, a.patient_age, a.patient_gender,
               a.bed_id, a.admission_date, a.admission_type, a.department,
               a.diagnosis, a.severity_score, a.comorbidities,
               a.predicted_los_days, a.predicted_discharge_date, a.status,
               b.bed_number, b.ward_type
        FROM patient_admissions a
        JOIN hospital_beds b ON b.bed_id = a.bed_id
        WHERE a.status = 'admitted'
        ORDER BY a.predicted_discharge_date ASC
    """)

    enriched_active = []
    discharges_today_count = 0
    discharges_48h_count = 0

    for adm in active_admissions:
        a_dict = dict(adm)
        d_pred = date.fromisoformat(str(adm["predicted_discharge_date"])[:10])
        days_left = (d_pred - today).days

        a_dict["days_remaining"] = days_left
        a_dict["admission_date_str"] = str(adm["admission_date"])[:10]
        a_dict["predicted_discharge_str"] = str(adm["predicted_discharge_date"])[:10]

        if days_left < 0:
            a_dict["countdown_badge"] = "danger"
            a_dict["countdown_label"] = f"Overdue ({abs(days_left)}d)"
        elif days_left == 0:
            a_dict["countdown_badge"] = "warning"
            a_dict["countdown_label"] = "Expected Today"
            discharges_today_count += 1
            discharges_48h_count += 1
        elif days_left == 1:
            a_dict["countdown_badge"] = "info"
            a_dict["countdown_label"] = "Tomorrow"
            discharges_48h_count += 1
        else:
            a_dict["countdown_badge"] = "primary"
            a_dict["countdown_label"] = f"In {days_left} days"

        enriched_active.append(a_dict)

    # Discharged Patients (for ML Accuracy Evaluation)
    discharged_cases = query_db("""
        SELECT a.admission_id, a.patient_name, a.patient_age, a.patient_gender,
               a.admission_date, a.actual_discharge_date, a.predicted_discharge_date,
               a.predicted_los_days, a.department, a.diagnosis, a.discharge_summary,
               b.bed_number, b.ward_type
        FROM patient_admissions a
        JOIN hospital_beds b ON b.bed_id = a.bed_id
        WHERE a.status = 'discharged'
        ORDER BY a.actual_discharge_date DESC
        LIMIT 20
    """)

    enriched_discharged = []
    diff_sum = 0.0
    for case in discharged_cases:
        c_dict = dict(case)
        d_in = date.fromisoformat(str(case["admission_date"])[:10])
        d_actual = date.fromisoformat(str(case["actual_discharge_date"])[:10])
        d_pred = date.fromisoformat(str(case["predicted_discharge_date"])[:10])

        actual_stay_days = max(1, (d_actual - d_in).days)
        pred_stay_days = round(float(case["predicted_los_days"]), 1)
        variance_days = abs(actual_stay_days - pred_stay_days)
        diff_sum += variance_days

        c_dict["actual_stay_days"] = actual_stay_days
        c_dict["pred_stay_days"] = pred_stay_days
        c_dict["variance_days"] = round(variance_days, 1)
        c_dict["admission_date_str"] = str(case["admission_date"])[:10]
        c_dict["actual_discharge_str"] = str(case["actual_discharge_date"])[:10]
        c_dict["predicted_discharge_str"] = str(case["predicted_discharge_date"])[:10]
        enriched_discharged.append(c_dict)

    avg_variance = round(diff_sum / len(discharged_cases), 2) if discharged_cases else 0.8
    historical_accuracy = round(max(70.0, (1.0 - (avg_variance / 5.0)) * 100), 1)

    # 7-Day Bed Availability Forecast based on Predicted Discharges
    available_beds_now = query_db("SELECT COUNT(*) AS total FROM hospital_beds WHERE status = 'available'", fetchone=True)["total"]
    forecast_days = []
    cumulative_freed = 0

    for i in range(7):
        target_date = today + timedelta(days=i)
        t_str = target_date.isoformat()
        freed = sum(1 for a in active_admissions if str(a["predicted_discharge_date"])[:10] == t_str)
        cumulative_freed += freed
        forecast_days.append({
            "date": t_str,
            "label": "Today" if i == 0 else ("Tomorrow" if i == 1 else target_date.strftime("%a, %b %d")),
            "expected_discharges": freed,
            "estimated_available_beds": available_beds_now + cumulative_freed
        })

    # Available beds for new admission modal
    available_beds = query_db("SELECT bed_id, bed_number, ward_type, floor FROM hospital_beds WHERE status = 'available' ORDER BY ward_type, bed_number")
    departments = query_db("SELECT department_name FROM departments ORDER BY department_name")

    return render_template(
        "admissions.html",
        active_admissions=enriched_active,
        discharged_cases=enriched_discharged,
        forecast_days=forecast_days,
        available_beds=available_beds,
        departments=departments,
        ml_metrics=predictor.metrics,
        stats={
            "active_count": len(enriched_active),
            "discharges_today": discharges_today_count,
            "discharges_48h": discharges_48h_count,
            "available_beds_now": available_beds_now,
            "historical_cases": len(discharged_cases),
            "avg_variance_days": avg_variance,
            "historical_accuracy_pct": historical_accuracy
        },
        today=today_str
    )


@app.route("/admissions/new", methods=["POST"])
@login_required
@role_required("admin", "doctor")
def new_admission():
    patient_name = request.form.get("patient_name", "").strip()
    patient_age = request.form.get("patient_age", "").strip()
    patient_gender = request.form.get("patient_gender", "Other").strip()
    bed_id = request.form.get("bed_id", "").strip()
    admission_date = request.form.get("admission_date", "").strip()
    admission_type = request.form.get("admission_type", "Elective").strip()
    department = request.form.get("department", "General Medicine").strip()
    diagnosis = request.form.get("diagnosis", "").strip()
    severity_score = request.form.get("severity_score", "2").strip()
    comorbidities = request.form.get("comorbidities", "None").strip()
    algorithm = request.form.get("algorithm", "random_forest").strip()

    if not patient_name or not patient_age or not bed_id or not admission_date or not diagnosis:
        flash("Please complete all required admission fields.", "danger")
        return redirect(url_for("admissions_view"))

    try:
        age_int = int(patient_age)
        bed_int = int(bed_id)
        sev_int = int(severity_score)
        adm_date = date.fromisoformat(admission_date)
    except ValueError:
        flash("Invalid age, bed, or admission date.", "danger")
        return redirect(url_for("admissions_view"))

    # Verify bed is available
    bed = query_db("SELECT bed_number, ward_type, status FROM hospital_beds WHERE bed_id = %s", (bed_int,), fetchone=True)
    if not bed or bed["status"] != "available":
        flash("The selected bed is no longer available. Please select another bed.", "warning")
        return redirect(url_for("admissions_view"))

    # Run AI Length of Stay Prediction
    pred_result = predictor.predict_length_of_stay(
        age=age_int,
        severity_score=sev_int,
        admission_type=admission_type,
        department=department,
        comorbidities_str=comorbidities,
        algorithm=algorithm
    )

    predicted_los = pred_result["predicted_los_days"]
    estimated_discharge_date = predictor.compute_discharge_date(adm_date, predicted_los)

    # Insert Admission Record
    query_db("""
        INSERT INTO patient_admissions
            (patient_name, patient_age, patient_gender, bed_id, admission_date,
             admission_type, department, diagnosis, severity_score, comorbidities,
             predicted_los_days, predicted_discharge_date, status)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'admitted')
    """, (
        patient_name, age_int, patient_gender, bed_int, adm_date,
        admission_type, department, diagnosis, sev_int, comorbidities or "None",
        predicted_los, estimated_discharge_date
    ), commit=True)

    # Mark Bed Occupied
    query_db("UPDATE hospital_beds SET status = 'occupied' WHERE bed_id = %s", (bed_int,), commit=True)

    flash(
        f"Patient '{patient_name}' admitted to Bed {bed['bed_number']} ({bed['ward_type']}). "
        f"AI Model ({pred_result['algorithm']}) predicts ~{predicted_los} days stay. "
        f"Estimated Discharge: {estimated_discharge_date.strftime('%b %d, %Y')}.",
        "success"
    )
    return redirect(url_for("admissions_view"))


@app.route("/admissions/re-estimate/<int:admission_id>", methods=["POST"])
@login_required
@role_required("admin", "doctor")
def reestimate_discharge(admission_id):
    adm = query_db("SELECT * FROM patient_admissions WHERE admission_id = %s AND status = 'admitted'", (admission_id,), fetchone=True)
    if not adm:
        flash("Admitted patient record not found.", "danger")
        return redirect(url_for("admissions_view"))

    new_severity = request.form.get("severity_score", str(adm["severity_score"])).strip()
    new_comorbidities = request.form.get("comorbidities", adm["comorbidities"]).strip()
    algorithm = request.form.get("algorithm", "random_forest").strip()

    try:
        sev_int = int(new_severity)
        adm_date = date.fromisoformat(str(adm["admission_date"])[:10])
    except ValueError:
        flash("Invalid severity score.", "danger")
        return redirect(url_for("admissions_view"))

    pred_result = predictor.predict_length_of_stay(
        age=adm["patient_age"],
        severity_score=sev_int,
        admission_type=adm["admission_type"],
        department=adm["department"],
        comorbidities_str=new_comorbidities,
        algorithm=algorithm
    )

    new_los = pred_result["predicted_los_days"]
    new_discharge_date = predictor.compute_discharge_date(adm_date, new_los)

    query_db("""
        UPDATE patient_admissions
        SET severity_score = %s, comorbidities = %s,
            predicted_los_days = %s, predicted_discharge_date = %s
        WHERE admission_id = %s
    """, (sev_int, new_comorbidities or "None", new_los, new_discharge_date, admission_id), commit=True)

    flash(
        f"Updated stay forecast for '{adm['patient_name']}': New predicted stay is {new_los} days "
        f"(Discharge: {new_discharge_date.strftime('%b %d, %Y')}) based on latest clinical condition.",
        "info"
    )
    return redirect(url_for("admissions_view"))


@app.route("/admissions/discharge/<int:admission_id>", methods=["POST"])
@login_required
@role_required("admin", "doctor")
def discharge_patient(admission_id):
    adm = query_db("""
        SELECT a.*, b.bed_number
        FROM patient_admissions a
        JOIN hospital_beds b ON b.bed_id = a.bed_id
        WHERE a.admission_id = %s AND a.status = 'admitted'
    """, (admission_id,), fetchone=True)

    if not adm:
        flash("Active patient admission not found.", "danger")
        return redirect(url_for("admissions_view"))

    discharge_date_str = request.form.get("actual_discharge_date", date.today().isoformat()).strip()
    summary = request.form.get("discharge_summary", "").strip()

    try:
        actual_discharge_date = date.fromisoformat(discharge_date_str)
        adm_date = date.fromisoformat(str(adm["admission_date"])[:10])
    except ValueError:
        flash("Invalid discharge date format.", "danger")
        return redirect(url_for("admissions_view"))

    # Update patient admission record
    query_db("""
        UPDATE patient_admissions
        SET status = 'discharged', actual_discharge_date = %s, discharge_summary = %s
        WHERE admission_id = %s
    """, (actual_discharge_date, summary or "Patient clinically stabilized and cleared for discharge.", admission_id), commit=True)

    # Free the bed
    query_db("UPDATE hospital_beds SET status = 'available' WHERE bed_id = %s", (adm["bed_id"],), commit=True)

    # Evaluate ML prediction performance on this case
    actual_stay = max(1, (actual_discharge_date - adm_date).days)
    predicted_stay = round(float(adm["predicted_los_days"]), 1)
    diff = round(abs(actual_stay - predicted_stay), 1)

    flash(
        f"Patient '{adm['patient_name']}' discharged from Bed {adm['bed_number']}. "
        f"Actual stay: {actual_stay} days (AI prediction was {predicted_stay} days, variance: {diff} days).",
        "success"
    )
    return redirect(url_for("admissions_view"))


@app.route("/api/predict-los", methods=["POST"])
def api_predict_los():
    data = request.get_json() or {}
    age = data.get("age", 45)
    severity = data.get("severity", 2)
    admission_type = data.get("admission_type", "Elective")
    department = data.get("department", "General Medicine")
    comorbidities = data.get("comorbidities", "")
    algorithm = data.get("algorithm", "random_forest")
    adm_date_str = data.get("admission_date", date.today().isoformat())

    try:
        adm_date = date.fromisoformat(adm_date_str)
    except ValueError:
        adm_date = date.today()

    res = predictor.predict_length_of_stay(
        age=age,
        severity_score=severity,
        admission_type=admission_type,
        department=department,
        comorbidities_str=comorbidities,
        algorithm=algorithm
    )

    d_pred = predictor.compute_discharge_date(adm_date, res["predicted_los_days"])
    res["predicted_discharge_date"] = d_pred.isoformat()
    res["predicted_discharge_formatted"] = d_pred.strftime("%a, %b %d, %Y")

    return jsonify(res)


# ==========================================================
# MODULE 4: Organ Donation Registration System
# ==========================================================
@app.route("/organ-donation")
def organ_donation():
    stats = {
        "total_donors": query_db("SELECT COUNT(*) AS total FROM organ_donors", fetchone=True)["total"],
        "active_donors": query_db("SELECT COUNT(*) AS total FROM organ_donors WHERE status = 'active'", fetchone=True)["total"],
        "cornea_pledges": query_db("SELECT COUNT(*) AS total FROM organ_donors WHERE organs_pledged LIKE '%Corneas%' AND status = 'active'", fetchone=True)["total"],
        "kidney_pledges": query_db("SELECT COUNT(*) AS total FROM organ_donors WHERE organs_pledged LIKE '%Kidneys%' AND status = 'active'", fetchone=True)["total"],
        "heart_pledges": query_db("SELECT COUNT(*) AS total FROM organ_donors WHERE organs_pledged LIKE '%Heart%' AND status = 'active'", fetchone=True)["total"]
    }
    return render_template("organ_donation.html", stats=stats)


@app.route("/organ-donation/register", methods=["POST"])
def register_organ_donor():
    full_name = request.form.get("full_name", "").strip()
    email = request.form.get("email", "").strip().lower()
    phone = request.form.get("phone", "").strip()
    age = request.form.get("age", "").strip()
    gender = request.form.get("gender", "Other").strip()
    blood_group = request.form.get("blood_group", "").strip().upper()
    emergency_contact_name = request.form.get("emergency_contact_name", "").strip()
    emergency_contact_phone = request.form.get("emergency_contact_phone", "").strip()
    consent = request.form.get("consent_acknowledged")

    organs_selected = request.form.getlist("organs")

    if not full_name or not email or not phone or not age or not blood_group or not emergency_contact_name or not emergency_contact_phone:
        flash("Please complete all personal and emergency contact fields.", "danger")
        return redirect(url_for("organ_donation"))

    if not consent:
        flash("You must review and check the voluntary consent acknowledgment.", "warning")
        return redirect(url_for("organ_donation"))

    if not organs_selected:
        flash("Please select at least one organ or tissue you wish to pledge.", "warning")
        return redirect(url_for("organ_donation"))

    try:
        age_int = int(age)
        if age_int < 18:
            flash("Under current guidelines, online donor pledge registration requires donor to be 18 years or older.", "warning")
            return redirect(url_for("organ_donation"))
    except ValueError:
        flash("Invalid age.", "danger")
        return redirect(url_for("organ_donation"))

    # Generate unique registration reference number: ODR-YYYYMMDD-XXXX
    date_part = datetime.now().strftime("%Y%m%d")
    random_part = f"{random.randint(1000, 9999)}"
    ref_number = f"ODR-{date_part}-{random_part}"

    # Ensure uniqueness
    while query_db("SELECT donor_id FROM organ_donors WHERE reference_number = %s", (ref_number,), fetchone=True):
        random_part = f"{random.randint(1000, 9999)}"
        ref_number = f"ODR-{date_part}-{random_part}"

    organs_str = ", ".join(organs_selected)

    query_db("""
        INSERT INTO organ_donors
            (reference_number, full_name, email, phone, age, gender, blood_group,
             emergency_contact_name, emergency_contact_phone, organs_pledged, consent_acknowledged, status)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 1, 'active')
    """, (
        ref_number, full_name, email, phone, age_int, gender, blood_group,
        emergency_contact_name, emergency_contact_phone, organs_str
    ), commit=True)

    flash(
        f"Thank you for giving the gift of life, {full_name}! Your voluntary donor pledge has been recorded with Reference #{ref_number}.",
        "success"
    )
    return redirect(url_for("organ_donation_card", reference_number=ref_number))


@app.route("/organ-donation/card/<reference_number>")
def organ_donation_card(reference_number):
    donor = query_db("SELECT * FROM organ_donors WHERE reference_number = %s", (reference_number,), fetchone=True)
    if not donor:
        flash("Donor pledge record not found.", "warning")
        return redirect(url_for("organ_donation"))

    d_dict = dict(donor)
    d_dict["created_str"] = str(donor["created_at"])[:10]
    return render_template("donor_card.html", donor=d_dict)


@app.route("/organ-donation/lookup", methods=["GET", "POST"])
def organ_donation_lookup():
    donor = None
    if request.method == "POST":
        ref = request.form.get("reference_number", "").strip().upper()
        phone = request.form.get("phone", "").strip()

        if not ref or not phone:
            flash("Please enter both your Reference Number and Registered Phone.", "warning")
        else:
            donor = query_db("""
                SELECT * FROM organ_donors
                WHERE reference_number = %s AND phone = %s
            """, (ref, phone), fetchone=True)

            if not donor:
                flash("No matching pledge record found for that reference number and phone number.", "danger")

    return render_template("donor_lookup.html", donor=donor)


@app.route("/organ-donation/update", methods=["POST"])
def organ_donation_update():
    ref = request.form.get("reference_number", "").strip().upper()
    phone = request.form.get("phone", "").strip()

    donor = query_db("SELECT donor_id, full_name FROM organ_donors WHERE reference_number = %s AND phone = %s", (ref, phone), fetchone=True)
    if not donor:
        flash("Donor authentication failed.", "danger")
        return redirect(url_for("organ_donation_lookup"))

    new_emergency_name = request.form.get("emergency_contact_name", "").strip()
    new_emergency_phone = request.form.get("emergency_contact_phone", "").strip()
    organs_selected = request.form.getlist("organs")

    if not new_emergency_name or not new_emergency_phone or not organs_selected:
        flash("Emergency contact and at least one pledged organ are required.", "warning")
        return redirect(url_for("organ_donation_lookup"))

    organs_str = ", ".join(organs_selected)

    query_db("""
        UPDATE organ_donors
        SET emergency_contact_name = %s, emergency_contact_phone = %s, organs_pledged = %s
        WHERE reference_number = %s
    """, (new_emergency_name, new_emergency_phone, organs_str, ref), commit=True)

    flash("Your organ donation pledge details have been successfully updated.", "success")
    return redirect(url_for("organ_donation_card", reference_number=ref))


@app.route("/organ-donation/withdraw", methods=["POST"])
def organ_donation_withdraw():
    ref = request.form.get("reference_number", "").strip().upper()
    phone = request.form.get("phone", "").strip()

    donor = query_db("SELECT donor_id, full_name FROM organ_donors WHERE reference_number = %s AND phone = %s", (ref, phone), fetchone=True)
    if not donor:
        flash("Pledge record could not be verified.", "danger")
        return redirect(url_for("organ_donation_lookup"))

    query_db("UPDATE organ_donors SET status = 'withdrawn' WHERE reference_number = %s", (ref,), commit=True)
    flash(f"Your pledge (Ref: {ref}) has been marked as Withdrawn. You may re-register at any time.", "info")
    return redirect(url_for("organ_donation"))


@app.route("/admin/organ-donations")
@login_required
@role_required("admin")
def admin_organ_donations():
    donors = query_db("SELECT * FROM organ_donors ORDER BY created_at DESC")

    blood_stats = query_db("SELECT blood_group, COUNT(*) as count FROM organ_donors WHERE status = 'active' GROUP BY blood_group ORDER BY count DESC")

    return render_template(
        "admin_organ_donations.html",
        donors=donors,
        blood_stats=blood_stats,
        total_active=sum(1 for d in donors if d["status"] == "active"),
        total_withdrawn=sum(1 for d in donors if d["status"] == "withdrawn")
    )


# ==========================================================
# Error Handlers
# ==========================================================

@app.errorhandler(403)
def forbidden(_error):
    return render_template("base.html", content_error="Access Denied: You do not have permission to view this resource."), 403


@app.errorhandler(404)
def not_found(_error):
    return render_template("base.html", content_error="Page Not Found: The requested resource does not exist."), 404


if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)

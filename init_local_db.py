import sqlite3
import os
from datetime import date, timedelta
from werkzeug.security import generate_password_hash

DB_PATH = os.path.join(os.path.dirname(__file__), "database", "hospital.db")


def init_local_sqlite():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    # Core Users Table
    c.execute("""
    CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY AUTOINCREMENT,
        full_name TEXT NOT NULL,
        email TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'patient',
        phone TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # Departments Table
    c.execute("""
    CREATE TABLE IF NOT EXISTS departments (
        department_id INTEGER PRIMARY KEY AUTOINCREMENT,
        department_name TEXT NOT NULL UNIQUE,
        description TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # Doctors Table
    c.execute("""
    CREATE TABLE IF NOT EXISTS doctors (
        doctor_id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL UNIQUE,
        department_id INTEGER NOT NULL,
        qualification TEXT NOT NULL,
        consultation_fee REAL NOT NULL DEFAULT 500.0,
        experience_years INTEGER DEFAULT 0,
        bio TEXT,
        FOREIGN KEY (user_id) REFERENCES users(user_id),
        FOREIGN KEY (department_id) REFERENCES departments(department_id)
    )
    """)

    # Doctor Availability Table
    c.execute("""
    CREATE TABLE IF NOT EXISTS doctor_availability (
        availability_id INTEGER PRIMARY KEY AUTOINCREMENT,
        doctor_id INTEGER NOT NULL,
        available_date DATE NOT NULL,
        start_time TIME NOT NULL,
        end_time TIME NOT NULL,
        slot_duration_mins INTEGER DEFAULT 15,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (doctor_id) REFERENCES doctors(doctor_id)
    )
    """)

    # Appointments Table
    c.execute("""
    CREATE TABLE IF NOT EXISTS appointments (
        appointment_id INTEGER PRIMARY KEY AUTOINCREMENT,
        patient_id INTEGER NOT NULL,
        doctor_id INTEGER NOT NULL,
        appointment_date DATE NOT NULL,
        appointment_time TIME NOT NULL,
        reason TEXT,
        status TEXT NOT NULL DEFAULT 'pending',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (patient_id) REFERENCES users(user_id),
        FOREIGN KEY (doctor_id) REFERENCES doctors(doctor_id)
    )
    """)

    # ==========================================================
    # FEATURE 1: Medicine Stock Tracker Tables
    # ==========================================================
    c.execute("""
    CREATE TABLE IF NOT EXISTS medicines (
        medicine_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        generic_name TEXT,
        category TEXT NOT NULL,
        batch_number TEXT NOT NULL UNIQUE,
        quantity INTEGER NOT NULL DEFAULT 0,
        min_threshold INTEGER NOT NULL DEFAULT 10,
        unit_price REAL NOT NULL DEFAULT 0.0,
        expiry_date DATE NOT NULL,
        manufacturer TEXT,
        storage_location TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    c.execute("""
    CREATE TABLE IF NOT EXISTS medicine_transactions (
        transaction_id INTEGER PRIMARY KEY AUTOINCREMENT,
        medicine_id INTEGER NOT NULL,
        transaction_type TEXT NOT NULL,
        quantity INTEGER NOT NULL,
        reason TEXT,
        performed_by TEXT DEFAULT 'Staff Pharmacist',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (medicine_id) REFERENCES medicines(medicine_id)
    )
    """)

    # ==========================================================
    # FEATURE 2: Bed Allocation & AI Discharge Prediction Tables
    # ==========================================================
    c.execute("""
    CREATE TABLE IF NOT EXISTS hospital_beds (
        bed_id INTEGER PRIMARY KEY AUTOINCREMENT,
        bed_number TEXT NOT NULL UNIQUE,
        ward_type TEXT NOT NULL,
        daily_charge REAL DEFAULT 1500.0,
        status TEXT NOT NULL DEFAULT 'available',
        floor TEXT DEFAULT '1st Floor',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    c.execute("""
    CREATE TABLE IF NOT EXISTS patient_admissions (
        admission_id INTEGER PRIMARY KEY AUTOINCREMENT,
        patient_name TEXT NOT NULL,
        patient_age INTEGER NOT NULL,
        patient_gender TEXT NOT NULL,
        bed_id INTEGER NOT NULL,
        admission_date DATE NOT NULL,
        admission_type TEXT NOT NULL,
        department TEXT NOT NULL,
        diagnosis TEXT NOT NULL,
        severity_score INTEGER NOT NULL DEFAULT 2,
        comorbidities TEXT DEFAULT 'None',
        predicted_los_days REAL NOT NULL DEFAULT 3.0,
        predicted_discharge_date DATE NOT NULL,
        actual_discharge_date DATE DEFAULT NULL,
        status TEXT NOT NULL DEFAULT 'admitted',
        discharge_summary TEXT DEFAULT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (bed_id) REFERENCES hospital_beds(bed_id)
    )
    """)

    # ==========================================================
    # FEATURE 3: Organ Donation Registration System Table
    # ==========================================================
    c.execute("""
    CREATE TABLE IF NOT EXISTS organ_donors (
        donor_id INTEGER PRIMARY KEY AUTOINCREMENT,
        reference_number TEXT NOT NULL UNIQUE,
        full_name TEXT NOT NULL,
        email TEXT NOT NULL,
        phone TEXT NOT NULL,
        age INTEGER NOT NULL,
        gender TEXT NOT NULL,
        blood_group TEXT NOT NULL,
        emergency_contact_name TEXT NOT NULL,
        emergency_contact_phone TEXT NOT NULL,
        organs_pledged TEXT NOT NULL,
        consent_acknowledged INTEGER NOT NULL DEFAULT 1,
        status TEXT NOT NULL DEFAULT 'active',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # ==========================================================
    # Seed Initial Data
    # ==========================================================

    # Seed Departments
    departments = [
        (1, "Cardiology", "Heart health, cardiovascular disorders, ECG, and blood pressure consultation."),
        (2, "Neurology", "Diagnosis and management of brain, spine, and nerve disorders."),
        (3, "Pediatrics", "Comprehensive healthcare, vaccinations, and growth monitoring for children."),
        (4, "Orthopedics", "Treatment for joint conditions, bone fractures, arthritis, and sports injuries."),
        (5, "General Medicine", "Primary care, preventive health examinations, and fever management.")
    ]
    c.executemany("INSERT OR IGNORE INTO departments (department_id, department_name, description) VALUES (?, ?, ?)", departments)

    # Seed Users
    users = [
        (1, "System Administrator", "admin@carepoint.com", generate_password_hash("Admin@1234"), "admin", "9876543210"),
        (2, "Dr. Rajesh Sharma", "dr.sharma@carepoint.com", generate_password_hash("Doctor@1234"), "doctor", "9876543211"),
        (3, "Dr. Ananya Roy", "dr.roy@carepoint.com", generate_password_hash("Doctor@1234"), "doctor", "9876543212"),
        (4, "Rahul Verma", "patient@carepoint.com", generate_password_hash("Patient@1234"), "patient", "9876543213")
    ]
    c.executemany("INSERT OR IGNORE INTO users (user_id, full_name, email, password_hash, role, phone) VALUES (?, ?, ?, ?, ?, ?)", users)

    # Seed Doctors
    doctors = [
        (1, 2, 1, "MBBS, MD (Cardiology) - AIIMS", 800.0, 12, "Senior cardiologist specializing in coronary artery disease and heart rhythm disorders."),
        (2, 3, 3, "MBBS, DCH, MD (Pediatrics)", 600.0, 9, "Dedicated pediatric specialist focused on child wellness, immunization, and adolescent health.")
    ]
    c.executemany("INSERT OR IGNORE INTO doctors (doctor_id, user_id, department_id, qualification, consultation_fee, experience_years, bio) VALUES (?, ?, ?, ?, ?, ?, ?)", doctors)

    # Prescriptions & Dispensed Medicines Table
    c.execute("""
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
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (appointment_id) REFERENCES appointments(appointment_id),
        FOREIGN KEY (patient_id) REFERENCES users(user_id),
        FOREIGN KEY (doctor_id) REFERENCES doctors(doctor_id)
    )
    """)

    # Dynamic Dates for Doctor Availability & Past Appointments
    today = date.today()
    today_str = today.isoformat()
    tomorrow_str = (today + timedelta(days=1)).isoformat()
    day_after_str = (today + timedelta(days=2)).isoformat()
    past_appt_date_1 = (today - timedelta(days=5)).isoformat()
    past_appt_date_2 = (today - timedelta(days=12)).isoformat()

    availabilities = [
        (1, 1, today_str, "09:00:00", "13:00:00", 15),
        (2, 1, today_str, "14:00:00", "18:00:00", 15),
        (3, 1, tomorrow_str, "09:00:00", "13:00:00", 15),
        (4, 1, day_after_str, "09:00:00", "13:00:00", 15),
        (5, 2, today_str, "10:00:00", "14:00:00", 15),
        (6, 2, tomorrow_str, "10:00:00", "14:00:00", 15)
    ]
    c.executemany("INSERT OR IGNORE INTO doctor_availability (availability_id, doctor_id, available_date, start_time, end_time, slot_duration_mins) VALUES (?, ?, ?, ?, ?, ?)", availabilities)

    # Seed Appointments (Upcoming and Past Completed with Prescriptions)
    appointments = [
        (1, 4, 1, today_str, '09:00:00', 'Regular cardiac checkup and BP review', 'confirmed'),
        (2, 4, 1, past_appt_date_1, '11:00:00', 'Lipid profile review and hypertension management', 'completed'),
        (3, 4, 2, past_appt_date_2, '10:30:00', 'Seasonal fever, sore throat and dry cough consultation', 'completed')
    ]
    c.executemany("""
    INSERT OR IGNORE INTO appointments
        (appointment_id, patient_id, doctor_id, appointment_date, appointment_time, reason, status)
    VALUES (?, ?, ?, ?, ?, ?, ?)
    """, appointments)

    # Seed Prescribed & Provided Medicines (Tablets Dispensed to Patient)
    sample_prescriptions = [
        (1, 2, 4, 1, 7, "Atorvastatin 20mg", 15, "Tablets", "1 Tablet daily at bedtime", 15, "Take at bedtime with water. Reduces LDL cholesterol.", "Provided / Dispensed"),
        (2, 2, 4, 1, 9, "Pantoprazole 40mg", 10, "Tablets", "1 Tablet once daily before breakfast", 10, "Take 30 minutes before morning breakfast.", "Provided / Dispensed"),
        (3, 3, 4, 2, 2, "Amoxicillin 250mg", 15, "Capsules", "1 Capsule 3 times daily (Morning, Noon, Night)", 5, "Complete entire 5-day course. Take after food.", "Provided / Dispensed"),
        (4, 3, 4, 2, 1, "Paracetamol 500mg", 10, "Tablets", "1 Tablet SOS (as needed for fever/pain)", 3, "Minimum 6 hours gap between doses. Do not exceed 4 daily.", "Provided / Dispensed")
    ]
    c.executemany("""
    INSERT OR IGNORE INTO prescriptions
        (prescription_id, appointment_id, patient_id, doctor_id, medicine_id,
         medicine_name, quantity, unit_type, dosage, duration_days, instructions, dispense_status)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, sample_prescriptions)


    # Seed Medicines (Includes Low-Stock, Nearing-Expiry, and Expired items for alerts)
    expired_date = (today - timedelta(days=25)).isoformat()
    nearing_expiry_1 = (today + timedelta(days=14)).isoformat()
    nearing_expiry_2 = (today + timedelta(days=28)).isoformat()
    healthy_date_1 = (today + timedelta(days=365)).isoformat()
    healthy_date_2 = (today + timedelta(days=540)).isoformat()

    medicines = [
        (1, "Paracetamol 500mg", "Acetaminophen", "Analgesics", "PARA-2024-08", 120, 25, 5.50, healthy_date_1, "Cipla Ltd", "Rack A-01"),
        (2, "Amoxicillin 250mg", "Amoxicillin Trihydrate", "Antibiotics", "AMX-2024-01", 14, 20, 12.00, nearing_expiry_1, "Sun Pharma", "Rack B-03"),  # Low stock + Nearing expiry!
        (3, "Ciprofloxacin 500mg", "Ciprofloxacin HCl", "Antibiotics", "CIP-2023-09", 32, 15, 18.50, expired_date, "Dr. Reddy's", "Rack B-07"),     # Expired!
        (4, "Azithromycin 500mg", "Azithromycin", "Antibiotics", "AZI-2025-03", 8, 15, 24.00, healthy_date_1, "Lupin Ltd", "Rack B-02"),             # Low stock!
        (5, "Insulin Glargine 100IU", "Insulin Glargine", "Antidiabetic", "INS-2025-06", 6, 12, 450.00, nearing_expiry_2, "Sanofi", "Cold Storage A"), # Low stock + Nearing expiry!
        (6, "Metformin 500mg", "Metformin HCl", "Antidiabetic", "MET-2025-11", 240, 30, 4.25, healthy_date_2, "Torrent Pharma", "Rack C-04"),
        (7, "Atorvastatin 20mg", "Atorvastatin Calcium", "Cardiovascular", "ATO-2024-12", 95, 20, 16.80, healthy_date_1, "Zydus Lifesciences", "Rack C-01"),
        (8, "Salbutamol Inhaler 100mcg", "Salbutamol Sulphate", "Respiratory", "SAL-2025-02", 18, 10, 135.00, healthy_date_1, "Cipla Ltd", "Rack D-02"),
        (9, "Pantoprazole 40mg", "Pantoprazole Sodium", "Gastrointestinal", "PAN-2025-04", 180, 25, 9.50, healthy_date_2, "Alkem Labs", "Rack D-05"),
        (10, "Ceftriaxone 1g IV", "Ceftriaxone Sodium", "Antibiotics", "CEF-2025-07", 45, 15, 88.00, healthy_date_1, "Mankind Pharma", "Rack B-09"),
        (11, "Ibuprofen 400mg", "Ibuprofen", "Analgesics", "IBU-2024-10", 7, 20, 6.20, healthy_date_1, "Abbott India", "Rack A-05"),                # Low stock!
        (12, "Oral Rehydration Salts", "ORS Formula", "Pediatric Care", "ORS-2025-01", 320, 50, 22.00, healthy_date_2, "FDC Ltd", "Rack E-01")
    ]
    c.executemany("""
    INSERT OR IGNORE INTO medicines
        (medicine_id, name, generic_name, category, batch_number, quantity, min_threshold, unit_price, expiry_date, manufacturer, storage_location)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, medicines)

    # Seed Medicine Transactions Log
    transactions = [
        (1, 1, 'IN', 150, 'Initial bulk pharmacy stocking', 'System Administrator', (today - timedelta(days=60)).isoformat()),
        (2, 1, 'OUT', 30, 'Dispensed to OPD ward prescription', 'Staff Pharmacist', (today - timedelta(days=10)).isoformat()),
        (3, 2, 'IN', 50, 'Monthly supply consignment batch AMX-2024-01', 'Staff Pharmacist', (today - timedelta(days=45)).isoformat()),
        (4, 2, 'OUT', 36, 'Dispensed for Pediatric and General Medicine', 'Staff Pharmacist', (today - timedelta(days=5)).isoformat()),
        (5, 5, 'OUT', 6, 'Dispensed to ICU Endocrine Patient', 'Staff Pharmacist', (today - timedelta(days=2)).isoformat()),
    ]
    c.executemany("""
    INSERT OR IGNORE INTO medicine_transactions
        (transaction_id, medicine_id, transaction_type, quantity, reason, performed_by, created_at)
    VALUES (?, ?, ?, ?, ?, ?, ?)
    """, transactions)

    # Seed Hospital Beds across multiple wards
    beds = [
        (1, "ER-01", "Emergency", 2000.0, "occupied", "Ground Floor"),
        (2, "ER-02", "Emergency", 2000.0, "occupied", "Ground Floor"),
        (3, "ER-03", "Emergency", 2000.0, "available", "Ground Floor"),
        (4, "ICU-01", "ICU", 5000.0, "occupied", "2nd Floor"),
        (5, "ICU-02", "ICU", 5000.0, "occupied", "2nd Floor"),
        (6, "ICU-03", "ICU", 5000.0, "available", "2nd Floor"),
        (7, "ICU-04", "ICU", 5000.0, "available", "2nd Floor"),
        (8, "CCU-01", "CCU", 4500.0, "occupied", "2nd Floor"),
        (9, "CCU-02", "CCU", 4500.0, "available", "2nd Floor"),
        (10, "GEN-101", "General Ward", 1200.0, "occupied", "1st Floor"),
        (11, "GEN-102", "General Ward", 1200.0, "available", "1st Floor"),
        (12, "GEN-103", "General Ward", 1200.0, "available", "1st Floor"),
        (13, "GEN-104", "General Ward", 1200.0, "available", "1st Floor"),
        (14, "PED-201", "Pediatric", 1500.0, "occupied", "3rd Floor"),
        (15, "PED-202", "Pediatric", 1500.0, "available", "3rd Floor"),
        (16, "SURG-301", "Surgery", 3000.0, "available", "3rd Floor"),
        (17, "SURG-302", "Surgery", 3000.0, "available", "3rd Floor")
    ]
    c.executemany("""
    INSERT OR IGNORE INTO hospital_beds
        (bed_id, bed_number, ward_type, daily_charge, status, floor)
    VALUES (?, ?, ?, ?, ?, ?)
    """, beds)

    # Seed Active Patient Admissions (with ML predicted discharge dates)
    admissions = [
        (
            1, "Meera Nair", 54, "Female", 1,
            (today - timedelta(days=1)).isoformat(), "Emergency", "Cardiology",
            "Acute Coronary Syndrome, severe chest pain and elevated troponin",
            3, "Hypertension, Type-2 Diabetes", 4.2, (today + timedelta(days=3)).isoformat(),
            None, "admitted", None
        ),
        (
            2, "Vikram Malhotra", 42, "Male", 2,
            (today - timedelta(days=2)).isoformat(), "Emergency", "Orthopedics",
            "Bimalleolar ankle fracture following motorcycle slip",
            2, "None", 4.0, (today + timedelta(days=2)).isoformat(),
            None, "admitted", None
        ),
        (
            3, "Anil Kapoor", 68, "Male", 4,
            (today - timedelta(days=3)).isoformat(), "Emergency", "Intensive Care",
            "Severe pneumonia with respiratory insufficiency and sepsis monitoring",
            4, "COPD, Hypertension", 6.5, (today + timedelta(days=3)).isoformat(),
            None, "admitted", None
        ),
        (
            4, "Sunita Rao", 33, "Female", 8,
            (today - timedelta(days=1)).isoformat(), "Urgent Referral", "Cardiology",
            "Supraventricular tachycardia, scheduled for cardioversion observation",
            2, "Asthma", 3.0, (today + timedelta(days=2)).isoformat(),
            None, "admitted", None
        ),
        (
            5, "Kavita Sen", 8, "Female", 14,
            (today - timedelta(days=1)).isoformat(), "Emergency", "Pediatrics",
            "Acute viral gastroenteritis with moderate dehydration",
            2, "None", 2.8, (today + timedelta(days=1)).isoformat(),
            None, "admitted", None
        ),
        # Seed Past Discharged Patients (Used for ML evaluation and comparison)
        (
            6, "Rohan Deshmukh", 29, "Male", 10,
            (today - timedelta(days=7)).isoformat(), "Elective", "General Medicine",
            "Acute gastroenteritis and electrolyte replenishment",
            1, "None", 3.0, (today - timedelta(days=4)).isoformat(),
            (today - timedelta(days=4)).isoformat(), "discharged", "Fully stabilized, oral rehydration completed."
        ),
        (
            7, "Savitri Devi", 72, "Female", 5,
            (today - timedelta(days=8)).isoformat(), "Emergency", "Cardiology",
            "Congestive Heart Failure exacerbation",
            3, "Hypertension, Chronic Kidney Disease", 5.5, (today - timedelta(days=3)).isoformat(),
            (today - timedelta(days=2)).isoformat(), "discharged", "Euvolemic state achieved, discharged on maintenance diuretic regimen."
        )
    ]
    c.executemany("""
    INSERT OR IGNORE INTO patient_admissions
        (admission_id, patient_name, patient_age, patient_gender, bed_id,
         admission_date, admission_type, department, diagnosis,
         severity_score, comorbidities, predicted_los_days, predicted_discharge_date,
         actual_discharge_date, status, discharge_summary)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, admissions)

    # Seed Organ Donation Pledges
    donors = [
        (
            1, "ODR-20261015-8812", "Aarav Krishnan", "aarav.k@example.com", "9811223344",
            31, "Male", "O+", "Pooja Krishnan (Spouse)", "9811223345",
            "Corneas, Kidneys, Heart, Liver, Lungs, Pancreas, Tissues",
            1, "active", (today - timedelta(days=15)).isoformat()
        ),
        (
            2, "ODR-20261022-4190", "Deepa Nambiar", "deepa.n@example.com", "9822334455",
            27, "Female", "B+", "Ramesh Nambiar (Father)", "9822334456",
            "Corneas, Kidneys",
            1, "active", (today - timedelta(days=8)).isoformat()
        ),
        (
            3, "ODR-20261028-6321", "Tanmay Joshi", "tanmay.j@example.com", "9833445566",
            45, "Male", "AB+", "Swati Joshi (Spouse)", "9833445567",
            "Corneas, Kidneys, Heart, Liver",
            1, "active", (today - timedelta(days=2)).isoformat()
        )
    ]
    c.executemany("""
    INSERT OR IGNORE INTO organ_donors
        (donor_id, reference_number, full_name, email, phone, age, gender,
         blood_group, emergency_contact_name, emergency_contact_phone,
         organs_pledged, consent_acknowledged, status, created_at)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, donors)

    conn.commit()
    conn.close()
    print("Local database initialized successfully at", DB_PATH)


if __name__ == "__main__":
    init_local_sqlite()

-- ==========================================================
-- Hospital Appointment & Management System Database Schema
-- Database Name: hospital_db
-- ==========================================================

CREATE DATABASE IF NOT EXISTS hospital_db;
USE hospital_db;

-- ----------------------------------------------------------
-- 1. Table structure for table `users`
-- ----------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
    user_id INT AUTO_INCREMENT PRIMARY KEY,
    full_name VARCHAR(150) NOT NULL,
    email VARCHAR(255) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('patient', 'doctor', 'admin') NOT NULL DEFAULT 'patient',
    phone VARCHAR(20) DEFAULT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ----------------------------------------------------------
-- 2. Table structure for table `departments`
-- ----------------------------------------------------------
CREATE TABLE IF NOT EXISTS departments (
    department_id INT AUTO_INCREMENT PRIMARY KEY,
    department_name VARCHAR(100) NOT NULL UNIQUE,
    description TEXT DEFAULT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ----------------------------------------------------------
-- 3. Table structure for table `doctors`
-- ----------------------------------------------------------
CREATE TABLE IF NOT EXISTS doctors (
    doctor_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL UNIQUE,
    department_id INT NOT NULL,
    qualification VARCHAR(150) NOT NULL,
    consultation_fee DECIMAL(10, 2) NOT NULL DEFAULT 500.00,
    experience_years INT DEFAULT 0,
    bio TEXT DEFAULT NULL,
    CONSTRAINT fk_doctor_user FOREIGN KEY (user_id)
        REFERENCES users(user_id) ON DELETE CASCADE,
    CONSTRAINT fk_doctor_department FOREIGN KEY (department_id)
        REFERENCES departments(department_id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ----------------------------------------------------------
-- 4. Table structure for table `doctor_availability`
-- ----------------------------------------------------------
CREATE TABLE IF NOT EXISTS doctor_availability (
    availability_id INT AUTO_INCREMENT PRIMARY KEY,
    doctor_id INT NOT NULL,
    available_date DATE NOT NULL,
    start_time TIME NOT NULL,
    end_time TIME NOT NULL,
    slot_duration_mins INT DEFAULT 15,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_availability_doctor FOREIGN KEY (doctor_id)
        REFERENCES doctors(doctor_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ----------------------------------------------------------
-- 5. Table structure for table `appointments`
-- ----------------------------------------------------------
CREATE TABLE IF NOT EXISTS appointments (
    appointment_id INT AUTO_INCREMENT PRIMARY KEY,
    patient_id INT NOT NULL,
    doctor_id INT NOT NULL,
    appointment_date DATE NOT NULL,
    appointment_time TIME NOT NULL,
    reason TEXT DEFAULT NULL,
    status ENUM('pending', 'confirmed', 'rejected', 'completed', 'cancelled') NOT NULL DEFAULT 'pending',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_appointment_patient FOREIGN KEY (patient_id)
        REFERENCES users(user_id) ON DELETE CASCADE,
    CONSTRAINT fk_appointment_doctor FOREIGN KEY (doctor_id)
        REFERENCES doctors(doctor_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ----------------------------------------------------------
-- Initial Seed Data for Demonstration & Evaluation
-- ----------------------------------------------------------

-- Seed Departments
INSERT IGNORE INTO departments (department_id, department_name, description) VALUES
(1, 'Cardiology', 'Heart health, cardiovascular disorders, ECG, and blood pressure consultation.'),
(2, 'Neurology', 'Diagnosis and management of brain, spine, and nerve disorders.'),
(3, 'Pediatrics', 'Comprehensive healthcare, vaccinations, and growth monitoring for children.'),
(4, 'Orthopedics', 'Treatment for joint conditions, bone fractures, arthritis, and sports injuries.'),
(5, 'General Medicine', 'Primary care, preventive health examinations, and fever management.');

-- Seed Users (Password for all demo accounts is listed below)
-- Admin:    admin@carepoint.com    | Admin@1234
-- Doctor 1: dr.sharma@carepoint.com | Doctor@1234
-- Doctor 2: dr.roy@carepoint.com    | Doctor@1234
-- Patient:  patient@carepoint.com  | Patient@1234
INSERT IGNORE INTO users (user_id, full_name, email, password_hash, role, phone) VALUES
(1, 'System Administrator', 'admin@carepoint.com', 'scrypt:32768:8:1$AURmT0X4gn8IaF9Y$4b8c84488aa7a09b51944681f4ddedc7b8a23b5eb60f2a1f4b408360972139d3e49d5185d62c78bc75618a1e49457760bcf17ffc5556cc74b59e49fc64d9e1ec', 'admin', '9876543210'),
(2, 'Dr. Rajesh Sharma', 'dr.sharma@carepoint.com', 'scrypt:32768:8:1$TrDSkgNnmRudG1kZ$7be5e6c3d83849e2fd634d91b63ca51574b2387bfd31424952ddb9b5672a639acd517a4afb99c8a648758d0777f6e0f9c3911582a580d7bdf81cfbe334975a61', 'doctor', '9876543211'),
(3, 'Dr. Ananya Roy', 'dr.roy@carepoint.com', 'scrypt:32768:8:1$TrDSkgNnmRudG1kZ$7be5e6c3d83849e2fd634d91b63ca51574b2387bfd31424952ddb9b5672a639acd517a4afb99c8a648758d0777f6e0f9c3911582a580d7bdf81cfbe334975a61', 'doctor', '9876543212'),
(4, 'Rahul Verma', 'patient@carepoint.com', 'scrypt:32768:8:1$BwbaZ24k4bgr1ouB$23547d5a968d6b35967c27eefeb5fdde53821ce63d75e4a855f8988dc5a14d67d62c30653882ce2d288f163bf2d4fa6e472635d5ed1bc686a7be2c4bc25e302c', 'patient', '9876543213');

-- Seed Doctors Profile
INSERT IGNORE INTO doctors (doctor_id, user_id, department_id, qualification, consultation_fee, experience_years, bio) VALUES
(1, 2, 1, 'MBBS, MD (Cardiology) - AIIMS', 800.00, 12, 'Senior cardiologist specializing in coronary artery disease and heart rhythm disorders.'),
(2, 3, 3, 'MBBS, DCH, MD (Pediatrics)', 600.00, 9, 'Dedicated pediatric specialist focused on child wellness, immunization, and adolescent health.');

-- Seed Dynamic Availability (Current day and next 7 days for easy testing)
INSERT IGNORE INTO doctor_availability (doctor_id, available_date, start_time, end_time, slot_duration_mins) VALUES
(1, CURDATE(), '09:00:00', '13:00:00', 15),
(1, CURDATE(), '14:00:00', '18:00:00', 15),
(1, DATE_ADD(CURDATE(), INTERVAL 1 DAY), '09:00:00', '13:00:00', 15),
(1, DATE_ADD(CURDATE(), INTERVAL 2 DAY), '09:00:00', '13:00:00', 15),
(1, DATE_ADD(CURDATE(), INTERVAL 3 DAY), '09:00:00', '13:00:00', 15),
(2, CURDATE(), '10:00:00', '14:00:00', 15),
(2, CURDATE(), '16:00:00', '20:00:00', 15),
(2, DATE_ADD(CURDATE(), INTERVAL 1 DAY), '10:00:00', '14:00:00', 15),
(2, DATE_ADD(CURDATE(), INTERVAL 2 DAY), '10:00:00', '14:00:00', 15);

-- Seed Sample Active Appointment for Estimated Waiting Time demonstration
INSERT IGNORE INTO appointments (appointment_id, patient_id, doctor_id, appointment_date, appointment_time, reason, status) VALUES
(1, 4, 1, CURDATE(), '09:00:00', 'Regular cardiac checkup and BP review', 'confirmed');

-- ----------------------------------------------------------
-- 6. Table structure for table `medicines`
-- ----------------------------------------------------------
CREATE TABLE IF NOT EXISTS medicines (
    medicine_id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(150) NOT NULL,
    generic_name VARCHAR(150) DEFAULT NULL,
    category VARCHAR(100) NOT NULL,
    batch_number VARCHAR(50) NOT NULL UNIQUE,
    quantity INT NOT NULL DEFAULT 0,
    min_threshold INT NOT NULL DEFAULT 10,
    unit_price DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
    expiry_date DATE NOT NULL,
    manufacturer VARCHAR(150) DEFAULT NULL,
    storage_location VARCHAR(100) DEFAULT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ----------------------------------------------------------
-- 7. Table structure for table `medicine_transactions`
-- ----------------------------------------------------------
CREATE TABLE IF NOT EXISTS medicine_transactions (
    transaction_id INT AUTO_INCREMENT PRIMARY KEY,
    medicine_id INT NOT NULL,
    transaction_type ENUM('IN', 'OUT', 'ADJUSTMENT') NOT NULL,
    quantity INT NOT NULL,
    reason VARCHAR(255) DEFAULT NULL,
    performed_by VARCHAR(100) DEFAULT 'Staff Pharmacist',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_transaction_medicine FOREIGN KEY (medicine_id)
        REFERENCES medicines(medicine_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ----------------------------------------------------------
-- 8. Table structure for table `hospital_beds`
-- ----------------------------------------------------------
CREATE TABLE IF NOT EXISTS hospital_beds (
    bed_id INT AUTO_INCREMENT PRIMARY KEY,
    bed_number VARCHAR(20) NOT NULL UNIQUE,
    ward_type VARCHAR(50) NOT NULL,
    daily_charge DECIMAL(10, 2) DEFAULT 1500.00,
    status ENUM('available', 'occupied', 'maintenance', 'reserved') NOT NULL DEFAULT 'available',
    floor VARCHAR(50) DEFAULT '1st Floor',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ----------------------------------------------------------
-- 9. Table structure for table `patient_admissions`
-- ----------------------------------------------------------
CREATE TABLE IF NOT EXISTS patient_admissions (
    admission_id INT AUTO_INCREMENT PRIMARY KEY,
    patient_name VARCHAR(150) NOT NULL,
    patient_age INT NOT NULL,
    patient_gender VARCHAR(20) NOT NULL,
    bed_id INT NOT NULL,
    admission_date DATE NOT NULL,
    admission_type ENUM('Emergency', 'Elective', 'Urgent Referral') NOT NULL,
    department VARCHAR(100) NOT NULL,
    diagnosis TEXT NOT NULL,
    severity_score INT NOT NULL DEFAULT 2,
    comorbidities VARCHAR(255) DEFAULT 'None',
    predicted_los_days DECIMAL(4, 1) NOT NULL DEFAULT 3.0,
    predicted_discharge_date DATE NOT NULL,
    actual_discharge_date DATE DEFAULT NULL,
    status ENUM('admitted', 'discharged', 'transferred') NOT NULL DEFAULT 'admitted',
    discharge_summary TEXT DEFAULT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_admission_bed FOREIGN KEY (bed_id)
        REFERENCES hospital_beds(bed_id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ----------------------------------------------------------
-- 10. Table structure for table `organ_donors`
-- ----------------------------------------------------------
CREATE TABLE IF NOT EXISTS organ_donors (
    donor_id INT AUTO_INCREMENT PRIMARY KEY,
    reference_number VARCHAR(30) NOT NULL UNIQUE,
    full_name VARCHAR(150) NOT NULL,
    email VARCHAR(150) NOT NULL,
    phone VARCHAR(20) NOT NULL,
    age INT NOT NULL,
    gender VARCHAR(20) NOT NULL,
    blood_group VARCHAR(10) NOT NULL,
    emergency_contact_name VARCHAR(150) NOT NULL,
    emergency_contact_phone VARCHAR(20) NOT NULL,
    organs_pledged TEXT NOT NULL,
    consent_acknowledged TINYINT(1) NOT NULL DEFAULT 1,
    status ENUM('active', 'withdrawn', 'suspended') NOT NULL DEFAULT 'active',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Seed Sample Medicines
INSERT IGNORE INTO medicines (medicine_id, name, generic_name, category, batch_number, quantity, min_threshold, unit_price, expiry_date, manufacturer, storage_location) VALUES
(1, 'Paracetamol 500mg', 'Acetaminophen', 'Analgesics', 'PARA-2024-08', 120, 25, 5.50, DATE_ADD(CURDATE(), INTERVAL 365 DAY), 'Cipla Ltd', 'Rack A-01'),
(2, 'Amoxicillin 250mg', 'Amoxicillin Trihydrate', 'Antibiotics', 'AMX-2024-01', 14, 20, 12.00, DATE_ADD(CURDATE(), INTERVAL 14 DAY), 'Sun Pharma', 'Rack B-03'),
(3, 'Ciprofloxacin 500mg', 'Ciprofloxacin HCl', 'Antibiotics', 'CIP-2023-09', 32, 15, 18.50, DATE_SUB(CURDATE(), INTERVAL 25 DAY), 'Dr. Reddy\'s', 'Rack B-07'),
(4, 'Azithromycin 500mg', 'Azithromycin', 'Antibiotics', 'AZI-2025-03', 8, 15, 24.00, DATE_ADD(CURDATE(), INTERVAL 365 DAY), 'Lupin Ltd', 'Rack B-02'),
(5, 'Insulin Glargine 100IU', 'Insulin Glargine', 'Antidiabetic', 'INS-2025-06', 6, 12, 450.00, DATE_ADD(CURDATE(), INTERVAL 28 DAY), 'Sanofi', 'Cold Storage A'),
(6, 'Metformin 500mg', 'Metformin HCl', 'Antidiabetic', 'MET-2025-11', 240, 30, 4.25, DATE_ADD(CURDATE(), INTERVAL 500 DAY), 'Torrent Pharma', 'Rack C-04'),
(7, 'Atorvastatin 20mg', 'Atorvastatin Calcium', 'Cardiovascular', 'ATO-2024-12', 95, 20, 16.80, DATE_ADD(CURDATE(), INTERVAL 365 DAY), 'Zydus Lifesciences', 'Rack C-01'),
(8, 'Salbutamol Inhaler 100mcg', 'Salbutamol Sulphate', 'Respiratory', 'SAL-2025-02', 18, 10, 135.00, DATE_ADD(CURDATE(), INTERVAL 365 DAY), 'Cipla Ltd', 'Rack D-02'),
(9, 'Pantoprazole 40mg', 'Pantoprazole Sodium', 'Gastrointestinal', 'PAN-2025-04', 180, 25, 9.50, DATE_ADD(CURDATE(), INTERVAL 500 DAY), 'Alkem Labs', 'Rack D-05'),
(10, 'Ceftriaxone 1g IV', 'Ceftriaxone Sodium', 'Antibiotics', 'CEF-2025-07', 45, 15, 88.00, DATE_ADD(CURDATE(), INTERVAL 365 DAY), 'Mankind Pharma', 'Rack B-09'),
(11, 'Ibuprofen 400mg', 'Ibuprofen', 'Analgesics', 'IBU-2024-10', 7, 20, 6.20, DATE_ADD(CURDATE(), INTERVAL 365 DAY), 'Abbott India', 'Rack A-05'),
(12, 'Oral Rehydration Salts', 'ORS Formula', 'Pediatric Care', 'ORS-2025-01', 320, 50, 22.00, DATE_ADD(CURDATE(), INTERVAL 500 DAY), 'FDC Ltd', 'Rack E-01');

-- Seed Sample Hospital Beds
INSERT IGNORE INTO hospital_beds (bed_id, bed_number, ward_type, daily_charge, status, floor) VALUES
(1, 'ER-01', 'Emergency', 2000.00, 'occupied', 'Ground Floor'),
(2, 'ER-02', 'Emergency', 2000.00, 'occupied', 'Ground Floor'),
(3, 'ER-03', 'Emergency', 2000.00, 'available', 'Ground Floor'),
(4, 'ICU-01', 'ICU', 5000.00, 'occupied', '2nd Floor'),
(5, 'ICU-02', 'ICU', 5000.00, 'occupied', '2nd Floor'),
(6, 'ICU-03', 'ICU', 5000.00, 'available', '2nd Floor'),
(7, 'ICU-04', 'ICU', 5000.00, 'available', '2nd Floor'),
(8, 'CCU-01', 'CCU', 4500.00, 'occupied', '2nd Floor'),
(9, 'CCU-02', 'CCU', 4500.00, 'available', '2nd Floor'),
(10, 'GEN-101', 'General Ward', 1200.00, 'occupied', '1st Floor'),
(11, 'GEN-102', 'General Ward', 1200.00, 'available', '1st Floor'),
(12, 'GEN-103', 'General Ward', 1200.00, 'available', '1st Floor'),
(13, 'GEN-104', 'General Ward', 1200.00, 'available', '1st Floor'),
(14, 'PED-201', 'Pediatric', 1500.00, 'occupied', '3rd Floor'),
(15, 'PED-202', 'Pediatric', 1500.00, 'available', '3rd Floor'),
(16, 'SURG-301', 'Surgery', 3000.00, 'available', '3rd Floor'),
(17, 'SURG-302', 'Surgery', 3000.00, 'available', '3rd Floor');

-- Seed Sample Patient Admissions
INSERT IGNORE INTO patient_admissions (admission_id, patient_name, patient_age, patient_gender, bed_id, admission_date, admission_type, department, diagnosis, severity_score, comorbidities, predicted_los_days, predicted_discharge_date, actual_discharge_date, status, discharge_summary) VALUES
(1, 'Meera Nair', 54, 'Female', 1, DATE_SUB(CURDATE(), INTERVAL 1 DAY), 'Emergency', 'Cardiology', 'Acute Coronary Syndrome, severe chest pain and elevated troponin', 3, 'Hypertension, Type-2 Diabetes', 4.2, DATE_ADD(CURDATE(), INTERVAL 3 DAY), NULL, 'admitted', NULL),
(2, 'Vikram Malhotra', 42, 'Male', 2, DATE_SUB(CURDATE(), INTERVAL 2 DAY), 'Emergency', 'Orthopedics', 'Bimalleolar ankle fracture following motorcycle slip', 2, 'None', 4.0, DATE_ADD(CURDATE(), INTERVAL 2 DAY), NULL, 'admitted', NULL),
(3, 'Anil Kapoor', 68, 'Male', 4, DATE_SUB(CURDATE(), INTERVAL 3 DAY), 'Emergency', 'Intensive Care', 'Severe pneumonia with respiratory insufficiency and sepsis monitoring', 4, 'COPD, Hypertension', 6.5, DATE_ADD(CURDATE(), INTERVAL 3 DAY), NULL, 'admitted', NULL),
(4, 'Sunita Rao', 33, 'Female', 8, DATE_SUB(CURDATE(), INTERVAL 1 DAY), 'Urgent Referral', 'Cardiology', 'Supraventricular tachycardia, scheduled for cardioversion observation', 2, 'Asthma', 3.0, DATE_ADD(CURDATE(), INTERVAL 2 DAY), NULL, 'admitted', NULL),
(5, 'Kavita Sen', 8, 'Female', 14, DATE_SUB(CURDATE(), INTERVAL 1 DAY), 'Emergency', 'Pediatrics', 'Acute viral gastroenteritis with moderate dehydration', 2, 'None', 2.8, DATE_ADD(CURDATE(), INTERVAL 1 DAY), NULL, 'admitted', NULL),
(6, 'Rohan Deshmukh', 29, 'Male', 10, DATE_SUB(CURDATE(), INTERVAL 7 DAY), 'Elective', 'General Medicine', 'Acute gastroenteritis and electrolyte replenishment', 1, 'None', 3.0, DATE_SUB(CURDATE(), INTERVAL 4 DAY), DATE_SUB(CURDATE(), INTERVAL 4 DAY), 'discharged', 'Fully stabilized, oral rehydration completed.'),
(7, 'Savitri Devi', 72, 'Female', 5, DATE_SUB(CURDATE(), INTERVAL 8 DAY), 'Emergency', 'Cardiology', 'Congestive Heart Failure exacerbation', 3, 'Hypertension, Chronic Kidney Disease', 5.5, DATE_SUB(CURDATE(), INTERVAL 3 DAY), DATE_SUB(CURDATE(), INTERVAL 2 DAY), 'discharged', 'Euvolemic state achieved, discharged on maintenance diuretic regimen.');

-- Seed Sample Organ Donation Pledges
INSERT IGNORE INTO organ_donors (donor_id, reference_number, full_name, email, phone, age, gender, blood_group, emergency_contact_name, emergency_contact_phone, organs_pledged, consent_acknowledged, status, created_at) VALUES
(1, 'ODR-20261015-8812', 'Aarav Krishnan', 'aarav.k@example.com', '9811223344', 31, 'Male', 'O+', 'Pooja Krishnan (Spouse)', '9811223345', 'Corneas, Kidneys, Heart, Liver, Lungs, Pancreas, Tissues', 1, 'active', DATE_SUB(CURDATE(), INTERVAL 15 DAY)),
(2, 'ODR-20261022-4190', 'Deepa Nambiar', 'deepa.n@example.com', '9822334455', 27, 'Female', 'B+', 'Ramesh Nambiar (Father)', '9822334456', 'Corneas, Kidneys', 1, 'active', DATE_SUB(CURDATE(), INTERVAL 8 DAY)),
(3, 'ODR-20261028-6321', 'Tanmay Joshi', 'tanmay.j@example.com', '9833445566', 45, 'Male', 'AB+', 'Swati Joshi (Spouse)', '9833445567', 'Corneas, Kidneys, Heart, Liver', 1, 'active', DATE_SUB(CURDATE(), INTERVAL 2 DAY));

-- ----------------------------------------------------------
-- 11. Table structure for table `prescriptions`
-- ----------------------------------------------------------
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
    instructions TEXT DEFAULT NULL,
    dispense_status VARCHAR(50) DEFAULT 'Provided / Dispensed',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_prescription_appointment FOREIGN KEY (appointment_id)
        REFERENCES appointments(appointment_id) ON DELETE CASCADE,
    CONSTRAINT fk_prescription_patient FOREIGN KEY (patient_id)
        REFERENCES users(user_id) ON DELETE CASCADE,
    CONSTRAINT fk_prescription_doctor FOREIGN KEY (doctor_id)
        REFERENCES doctors(doctor_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Seed Sample Past Completed Appointments
INSERT IGNORE INTO appointments (appointment_id, patient_id, doctor_id, appointment_date, appointment_time, reason, status) VALUES
(2, 4, 1, DATE_SUB(CURDATE(), INTERVAL 5 DAY), '11:00:00', 'Lipid profile review and hypertension management', 'completed'),
(3, 4, 2, DATE_SUB(CURDATE(), INTERVAL 12 DAY), '10:30:00', 'Seasonal fever, sore throat and dry cough consultation', 'completed');

-- Seed Sample Provided Tablets & Prescriptions
INSERT IGNORE INTO prescriptions (prescription_id, appointment_id, patient_id, doctor_id, medicine_id, medicine_name, quantity, unit_type, dosage, duration_days, instructions, dispense_status) VALUES
(1, 2, 4, 1, 7, 'Atorvastatin 20mg', 15, 'Tablets', '1 Tablet daily at bedtime', 15, 'Take at bedtime with water. Reduces LDL cholesterol.', 'Provided / Dispensed'),
(2, 2, 4, 1, 9, 'Pantoprazole 40mg', 10, 'Tablets', '1 Tablet once daily before breakfast', 10, 'Take 30 minutes before morning breakfast.', 'Provided / Dispensed'),
(3, 3, 4, 2, 2, 'Amoxicillin 250mg', 15, 'Capsules', '1 Capsule 3 times daily (Morning, Noon, Night)', 5, 'Complete entire 5-day course. Take after food.', 'Provided / Dispensed'),
(4, 3, 4, 2, 1, 'Paracetamol 500mg', 10, 'Tablets', '1 Tablet SOS (as needed for fever/pain)', 3, 'Minimum 6 hours gap between doses. Do not exceed 4 daily.', 'Provided / Dispensed');

-- ----------------------------------------------------------
-- 12. Table structure for table `medical_records`
-- ----------------------------------------------------------
CREATE TABLE IF NOT EXISTS medical_records (
    record_id INT AUTO_INCREMENT PRIMARY KEY,
    patient_id INT NOT NULL,
    appointment_id INT DEFAULT NULL,
    doctor_id INT DEFAULT NULL,
    record_type VARCHAR(60) NOT NULL,
    title VARCHAR(200) NOT NULL,
    description TEXT DEFAULT NULL,
    report_date DATE NOT NULL,
    file_name VARCHAR(255) DEFAULT NULL,
    stored_path VARCHAR(255) DEFAULT NULL,
    file_size INT DEFAULT 0,
    mime_type VARCHAR(100) DEFAULT NULL,
    uploaded_by VARCHAR(150) DEFAULT 'CarePoint Clinical Team',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_medrec_patient FOREIGN KEY (patient_id)
        REFERENCES users(user_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ----------------------------------------------------------
-- 13. Table structure for table `notifications`
-- ----------------------------------------------------------
CREATE TABLE IF NOT EXISTS notifications (
    notification_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    category VARCHAR(40) NOT NULL,
    title VARCHAR(180) NOT NULL,
    message TEXT NOT NULL,
    link_url VARCHAR(255) DEFAULT NULL,
    is_read TINYINT(1) NOT NULL DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_notif_user FOREIGN KEY (user_id)
        REFERENCES users(user_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ----------------------------------------------------------
-- 14. Table structure for table `patient_feedback`
-- ----------------------------------------------------------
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
    CONSTRAINT fk_fb_patient FOREIGN KEY (patient_id)
        REFERENCES users(user_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


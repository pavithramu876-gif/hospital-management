# CarePoint Hospital Appointment & Management System
## Academic Mini-Project Report & Documentation

---

### **Project Metadata**
* **Project Title:** CarePoint Hospital Appointment & Management System
* **Domain:** Healthcare Information Systems / Web Applications
* **Architecture:** 3-Tier Web Architecture (MVC Pattern)
* **Backend Framework:** Python Flask 3.x
* **Database:** MySQL / SQLite Dual-Engine Support
* **Frontend:** HTML5, CSS3, JavaScript (ES6+), Bootstrap 5
* **Authentication:** Role-Based Access Control (RBAC), Session-based with Scrypt Password Hashing

---

## 1. Abstract

In modern healthcare administration, manual appointment scheduling and walk-in consultation models frequently lead to severe waiting room congestion, double-booking conflicts, suboptimal doctor scheduling, and patient dissatisfaction. The **CarePoint Hospital Appointment & Management System** is a full-stack web application designed to streamline outpatient department (OPD) workflows, automate doctor-patient appointment scheduling, and provide transparency in patient waiting times.

The system implements a role-based access control (RBAC) architecture catering to three primary user roles: **Patients**, **Doctors**, and **Administrators**. Key features include real-time doctor availability management, transactional slot locking to eliminate double bookings, an automated queue delay calculation algorithm for estimated waiting times, and comprehensive administrative oversight over hospital departments, staff, and bookings.

---

## 2. Introduction & Problem Statement

### 2.1 Background
Hospitals and outpatient clinics often manage patient appointments using traditional physical registers or disjointed paper-based systems. These manual practices result in:
- Long, unpredictable patient waiting times in hospital waiting rooms.
- Inefficiencies in doctor timetable management and slot allocations.
- Double-booking errors caused by concurrent manual entries.
- Inability of patients to view doctor credentials, consultation fees, or availability in advance.
- Lack of centralized reporting metrics for hospital administrators.

### 2.2 Proposed Solution
The CarePoint Hospital System addresses these issues by offering an integrated, responsive web platform that:
1. Enables patients to search doctors by specialty, check slot availability, and book appointments 24/7.
2. Prevents concurrency conflicts during bookings using database row locks (`SELECT ... FOR UPDATE`).
3. Computes dynamic estimated wait times based on scheduled preceding consultations.
4. Equips doctors with an intuitive portal to manage consulting schedules and update appointment statuses in real time.
5. Provides hospital administrators with high-level analytics (patient counts, appointment status distributions, department load).

---

## 3. Existing System vs. Proposed System

| Feature / Metric | Existing (Manual / Legacy) System | CarePoint Hospital System |
| :--- | :--- | :--- |
| **Booking Mechanism** | Phone calls or in-person walk-ins | Self-service online booking portal |
| **Double Booking Risk** | High; manual human coordination errors | Zero; database transaction concurrency lock |
| **Queue Transparency** | Unknown; patients wait blindly | Real-time queue position & wait time estimation |
| **Doctor Availability** | Static paper rosters or verbal inquiries | Dynamic schedule creation & deletion by doctors |
| **Accessibility** | Limited to hospital operating hours | 24/7 availability on desktop & mobile devices |
| **Data Integrity & Security** | Physical registers prone to loss or damage | Encrypted credentials, relational foreign key constraints |
| **Administration** | Time-consuming manual tallying of records | Instant KPI dashboard with master appointment oversight |

---

## 4. System Objectives & Scope

### 4.1 Objectives
1. **Automate Scheduling:** Eliminate manual appointment logbooks and phone coordination.
2. **Prevent Scheduling Conflicts:** Guarantee that no two patients can claim the same time slot for a doctor.
3. **Enhance Patient Experience:** Provide queue visibility through estimated waiting time calculations.
4. **Empower Medical Staff:** Allow doctors to set their consultation hours and manage patient flow.
5. **Centralized Hospital Management:** Provide administrators with centralized control over departments, medical personnel, and appointments.

### 4.2 Scope
- **In Scope:** Patient registration, authentication, doctor directory with search, slot booking, conflict prevention, wait time calculation, doctor schedule definition, appointment confirmation/rejection/cancellation, department management, and administrative metrics.
- **Future Scope:** Online payment gateway integration, automated SMS/Email notifications, electronic medical record (EMR) uploads, and telemedicine video consultations.

---

## 5. Software Requirements Specification (SRS)

### 5.1 Hardware Requirements
* **Server Hardware (Minimum):**
  * Processor: Dual-core 2.0 GHz or higher (x86/x64)
  * RAM: 2 GB minimum (4 GB recommended)
  * Storage: 500 MB free disk space for application files and database
* **Client Hardware:**
  * Any desktop, laptop, tablet, or smartphone with a modern web browser.

### 5.2 Software Requirements
* **Operating System:** Windows 10/11, macOS, or Linux (Ubuntu 20.04+)
* **Programming Language:** Python 3.10+
* **Web Framework:** Flask 3.1+
* **Database Systems:** MySQL 8.0+ / SQLite 3 (dual-engine compatibility)
* **Frontend Stack:** HTML5, CSS3, JavaScript (Fetch API), Bootstrap 5.3 CDN
* **Key Python Libraries:**
  * `Flask` (Web routing, templates, sessions)
  * `mysql-connector-python` (MySQL connectivity)
  * `Werkzeug` (Password hashing via `scrypt`, secure request handling)

### 5.3 Functional Requirements
1. **User Authentication:** Secure registration and login with encrypted password storage.
2. **Role Authorization:** Granular routing restricted by user role (`patient`, `doctor`, `admin`).
3. **Doctor Search:** Multi-parameter search by doctor name, qualification, and medical department.
4. **Slot Generation & Booking:** Slot availability queried dynamically; bookings committed atomically.
5. **Estimated Wait Calculation:** Dynamic queue position delay computation.
6. **Appointment Status Management:** Lifecycle handling (`pending`, `confirmed`, `rejected`, `completed`, `cancelled`).
7. **Department Management:** Creation and cataloging of hospital clinical departments.

### 5.4 Non-Functional Requirements
1. **Security:** Industry-standard password hashing (`generate_password_hash` with scrypt); session isolation; SQL injection prevention via parameterized queries.
2. **Reliability & Fallback:** Dual database support (automatic fallback to SQLite if MySQL service is offline).
3. **Performance:** Sub-100ms response times for slot generation and appointment listings.
4. **Usability:** Responsive Bootstrap 5 UI supporting both mobile screens and desktop monitors.

---

## 6. System Architecture

The application adopts a standard **Three-Tier Architecture**:
1. **Presentation Tier (Client):** Responsive web templates written in HTML5/Bootstrap 5, utilizing JavaScript for asynchronous slot querying and wait time display.
2. **Application Tier (Business Logic):** Flask web server, request controllers, authorization decorators (`@login_required`, `@role_required`), queue calculation logic, and validation modules.
3. **Data Tier (Persistence):** Relational database (MySQL InnoDB / SQLite) managing referential integrity and transaction concurrency.

```
+-------------------------------------------------------------+
|                      PRESENTATION TIER                      |
|   HTML5 + CSS3 + Bootstrap 5 + JavaScript (Async Fetch)     |
|   [Patient Portal]     [Doctor Portal]     [Admin Portal]   |
+------------------------------+------------------------------+
                               | HTTP Requests / JSON API
                               v
+-------------------------------------------------------------+
|                      APPLICATION TIER                       |
|                     Python Flask (WSGI)                     |
|  - Authentication & RBAC        - Queue Delay Estimator     |
|  - Appointment Booking Engine   - Conflict Prevention Lock  |
+------------------------------+------------------------------+
                               | SQL (Parameterized)
                               v
+-------------------------------------------------------------+
|                          DATA TIER                          |
|         MySQL (InnoDB Engine) / SQLite3 (Fallback)          |
|  - Users (RBAC)         - Doctors         - Departments     |
|  - Doctor Availability  - Appointments    - Constraints     |
+-------------------------------------------------------------+
```

---

## 7. Database Design & Data Dictionary

### 7.1 Entity-Relationship (ER) Model Overview
* **Users (1) <---> (0..1) Doctors:** A user with role `doctor` possesses an extended doctor profile.
* **Departments (1) <---> (0..N) Doctors:** Each doctor belongs to one clinical department.
* **Doctors (1) <---> (0..N) Doctor Availability:** Doctors define multiple availability windows.
* **Users/Patients (1) <---> (0..N) Appointments:** A patient can book multiple appointments.
* **Doctors (1) <---> (0..N) Appointments:** A doctor receives multiple appointment bookings.

### 7.2 Data Dictionary

#### 1. Table: `users`
| Column Name | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `user_id` | INT | PRIMARY KEY, AUTO_INCREMENT | Unique identifier for each system user |
| `full_name` | VARCHAR(150) | NOT NULL | User's legal full name |
| `email` | VARCHAR(255) | UNIQUE, NOT NULL | Account login email address |
| `password_hash`| VARCHAR(255) | NOT NULL | Salted cryptographic password hash |
| `role` | ENUM | NOT NULL, DEFAULT 'patient' | Allowed values: `'patient'`, `'doctor'`, `'admin'` |
| `phone` | VARCHAR(20) | NULL | Contact phone number |
| `created_at` | TIMESTAMP | DEFAULT CURRENT_TIMESTAMP | Account creation timestamp |

#### 2. Table: `departments`
| Column Name | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `department_id` | INT | PRIMARY KEY, AUTO_INCREMENT | Unique identifier for medical department |
| `department_name`| VARCHAR(100)| UNIQUE, NOT NULL | Clinical specialty name (e.g., Cardiology) |
| `description` | TEXT | NULL | Department overview and services provided |
| `created_at` | TIMESTAMP | DEFAULT CURRENT_TIMESTAMP | Record creation timestamp |

#### 3. Table: `doctors`
| Column Name | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `doctor_id` | INT | PRIMARY KEY, AUTO_INCREMENT | Unique doctor profile ID |
| `user_id` | INT | UNIQUE, FOREIGN KEY (`users.user_id`) | References user login record |
| `department_id` | INT | FOREIGN KEY (`departments.department_id`) | References affiliated department |
| `qualification` | VARCHAR(150) | NOT NULL | Medical degrees (e.g., MBBS, MD) |
| `consultation_fee`| DECIMAL(10,2)| NOT NULL, DEFAULT 500.00 | Consultation fee in local currency |
| `experience_years`| INT | DEFAULT 0 | Years of clinical practice |
| `bio` | TEXT | NULL | Professional background summary |

#### 4. Table: `doctor_availability`
| Column Name | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `availability_id`| INT | PRIMARY KEY, AUTO_INCREMENT | Schedule slot window ID |
| `doctor_id` | INT | FOREIGN KEY (`doctors.doctor_id`) | Doctor offering the schedule |
| `available_date`| DATE | NOT NULL | Schedule calendar date |
| `start_time` | TIME | NOT NULL | Consultation window start time |
| `end_time` | TIME | NOT NULL | Consultation window end time |
| `slot_duration_mins`| INT | DEFAULT 15 | Duration allocated per consultation |

#### 5. Table: `appointments`
| Column Name | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `appointment_id`| INT | PRIMARY KEY, AUTO_INCREMENT | Unique booking reference ID |
| `patient_id` | INT | FOREIGN KEY (`users.user_id`) | Registered patient booking the slot |
| `doctor_id` | INT | FOREIGN KEY (`doctors.doctor_id`) | Assigned doctor |
| `appointment_date`| DATE | NOT NULL | Scheduled appointment date |
| `appointment_time`| TIME | NOT NULL | Scheduled appointment time |
| `reason` | TEXT | NULL | Symptoms or medical reason for visit |
| `status` | ENUM | NOT NULL, DEFAULT 'pending' | `'pending'`, `'confirmed'`, `'rejected'`, `'completed'`, `'cancelled'` |
| `created_at` | TIMESTAMP | DEFAULT CURRENT_TIMESTAMP | Booking submission timestamp |

#### 6. Table: `medicines`
| Column Name | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `medicine_id` | INT | PRIMARY KEY, AUTO_INCREMENT | Unique medicine stock ID |
| `name` | VARCHAR(150) | NOT NULL | Brand / product trade name |
| `generic_name` | VARCHAR(150) | NULL | Pharmacological active molecule |
| `category` | VARCHAR(100) | NOT NULL | Therapeutic category (e.g. Antibiotics) |
| `batch_number` | VARCHAR(50) | UNIQUE, NOT NULL | Pharmaceutical batch code |
| `quantity` | INT | NOT NULL, DEFAULT 0 | Current units on hand |
| `min_threshold` | INT | NOT NULL, DEFAULT 10 | Low-stock automated trigger point |
| `unit_price` | DECIMAL(10,2)| NOT NULL, DEFAULT 0.00 | Retail cost per unit |
| `expiry_date` | DATE | NOT NULL | Manufacturer expiration date |
| `storage_location`| VARCHAR(100)| NULL | Rack / cold storage compartment |

#### 7. Table: `medicine_transactions`
| Column Name | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `transaction_id`| INT | PRIMARY KEY, AUTO_INCREMENT | Unique transaction sequence ID |
| `medicine_id` | INT | FOREIGN KEY (`medicines.medicine_id`) | Associated product |
| `transaction_type`| ENUM('IN','OUT')| NOT NULL | Stock receipt or dispensing |
| `quantity` | INT | NOT NULL | Units adjusted |
| `reason` | VARCHAR(255) | NULL | Invoice reference or dispensing note |
| `performed_by` | VARCHAR(100) | DEFAULT 'Staff Pharmacist'| Account logging the adjustment |

#### 8. Table: `hospital_beds`
| Column Name | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `bed_id` | INT | PRIMARY KEY, AUTO_INCREMENT | Unique hospital bed identifier |
| `bed_number` | VARCHAR(20) | UNIQUE, NOT NULL | Bed code (e.g. `ICU-01`, `ER-03`) |
| `ward_type` | VARCHAR(50) | NOT NULL | Ward classification (`Emergency`, `ICU`, `CCU`, `General`, `Pediatric`, `Surgery`) |
| `daily_charge` | DECIMAL(10,2)| DEFAULT 1500.00 | Daily tariff |
| `status` | ENUM | DEFAULT 'available' | `'available'`, `'occupied'`, `'maintenance'`, `'reserved'` |
| `floor` | VARCHAR(50) | DEFAULT '1st Floor' | Building level / wing |

#### 9. Table: `patient_admissions`
| Column Name | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `admission_id` | INT | PRIMARY KEY, AUTO_INCREMENT | Inpatient admission ID |
| `patient_name` | VARCHAR(150) | NOT NULL | Full patient name |
| `patient_age` | INT | NOT NULL | Age in years |
| `bed_id` | INT | FOREIGN KEY (`hospital_beds.bed_id`) | Assigned bed |
| `admission_date`| DATE | NOT NULL | Date of hospital admission |
| `admission_type`| ENUM | NOT NULL | `'Emergency'`, `'Elective'`, `'Urgent Referral'` |
| `department` | VARCHAR(100) | NOT NULL | Specialty overseeing care |
| `severity_score`| INT | NOT NULL, DEFAULT 2 | Clinical triage index (Grade 1 to 4) |
| `predicted_los_days`| DECIMAL(4,1)| NOT NULL | Machine learning forecast stay duration |
| `predicted_discharge_date`| DATE | NOT NULL | Calculated AI target discharge milestone |
| `actual_discharge_date`| DATE | NULL | Date confirmed upon discharge |
| `status` | ENUM | DEFAULT 'admitted' | `'admitted'`, `'discharged'`, `'transferred'` |

#### 10. Table: `organ_donors`
| Column Name | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `donor_id` | INT | PRIMARY KEY, AUTO_INCREMENT | Registration pledge sequence ID |
| `reference_number`| VARCHAR(30)| UNIQUE, NOT NULL | Official tracking code (`ODR-YYYYMMDD-XXXX`) |
| `full_name` | VARCHAR(150) | NOT NULL | Donor legal name |
| `email` | VARCHAR(150) | NOT NULL | Email contact |
| `phone` | VARCHAR(20) | NOT NULL | Mobile number |
| `blood_group` | VARCHAR(10) | NOT NULL | ABO/Rh blood group |
| `emergency_contact_name`| VARCHAR(150)| NOT NULL | Next-of-Kin name for THOTA consent |
| `emergency_contact_phone`| VARCHAR(20)| NOT NULL | Next-of-Kin contact phone |
| `organs_pledged`| TEXT | NOT NULL | Comma-delimited list of pledged organs |
| `consent_acknowledged`| TINYINT(1)| DEFAULT 1 | Voluntary consent declaration flag |
| `status` | ENUM | DEFAULT 'active' | `'active'`, `'withdrawn'`, `'suspended'` |

---

## 8. Detailed Module Descriptions

### 8.1 Authentication & Security Module
- Implements secure user signup and login.
- Passwords are encrypted using Werkzeug's `scrypt` hashing algorithm.
- Session cookies track `user_id`, `full_name`, and `role`.
- Custom decorators `@login_required` and `@role_required` restrict access.

### 8.2 Patient Module
- **Doctor Directory Search:** Real-time filtering of doctors by medical department and search keywords.
- **Interactive Booking:** Fetches active schedules dynamically and computes queue delays.
- **Patient Dashboard:** Tracks active and historical appointments, status badges, fees, and waiting times.

### 8.3 Doctor Module
- **Schedule Management:** Doctors define consultation slots (date, time range, slot duration).
- **Appointment Queue:** Doctors review incoming bookings and update status to confirmed, completed, or rejected.

### 8.4 Administrator Module
- **Executive Analytics:** High-level dashboard for patients, doctors, departments, and appointments.
- **Master Ledger:** Global appointment oversight and staff governance.

### 8.5 💊 Medicine Stock Tracker Module
- **Real-Time Stock Monitoring:** Tracks quantities, pharmaceutical batch numbers, and unit costs.
- **Automated Expiry Detection:** Actively flags expired batches (`expiry < today`) and medicines nearing expiry within 30 days.
- **Low-Stock Triggers:** Triggers low-stock alerts when quantity $\le$ minimum threshold (default 10 units).
- **Audit Ledger:** Maintains full audit trail of stock additions (`IN`) and dispensary usage (`OUT`).
- **CSV Export:** Generates official downloadable inventory valuation reports.

### 8.6 🛏️ AI Bed Allocation & Emergency Capacity Module
- **Interactive Ward Bed Matrix:** Live status visualization across Emergency, ICU, CCU, General, Pediatric, and Surgery wards.
- **Critical Care Surge Telemetry:** Monitors ICU/Emergency headroom with automated Code Red ($>85\%$), Code Amber ($65\text{--}84\%$), and Code Green ($<65\%$) indicators.
- **AI Smart Bed Allocator:** Evaluates patient age, severity score (1-4), admission type, and department to recommend optimal available beds with percentage match scores and clinical reasoning.

### 8.7 🤖 AI Patient Discharge & Stay Duration (LOS) Prediction
- **Multi-Algorithm Regressors:** Includes Random Forest Regressor (Ensemble), Decision Tree Regressor, and Ridge Linear Regression.
- **Length of Stay Forecasting:** Predicts hospital stay duration based on severity, age, admission pathway, and comorbidities.
- **Target Discharge Calculation:** Automatically computes estimated discharge date ($\text{Admission Date} + \text{round}(\text{LOS})$).
- **7-Day Bed Availability Forecast:** Forecasts upcoming available beds based on scheduled patient discharges over the next week.
- **Model Accuracy Validation:** Compares predicted vs actual discharge dates upon discharge and tracks Mean Absolute Error (MAE) and accuracy variance.
- **Clinical Disclaimer:** Emphasizes that AI estimates support administrative hospital bed planning and never replace physician discharge authorization.

### 8.8 ❤️ Organ Donation Registration System
- **Voluntary Online Pledge Registration:** Allows citizens (18+) to register donation intentions and organ/tissue preferences (Corneas, Kidneys, Heart, Liver, Lungs, Pancreas, Tissues).
- **Unique Reference Number:** Generates unique tracking code formatted as `ODR-YYYYMMDD-XXXX`.
- **Digital Pledge Card:** Provides printable and downloadable digital organ donor card with donor details, blood group, and emergency contact.
- **Donor Lookup & Management:** Donors can search their record via reference number and phone to review preferences, update emergency contacts, or request withdrawal.
- **Administrative Registry & Analytics:** Provides hospital administrators with master donor records, active/withdrawn pledge metrics, and blood group distributions.
- **Regulatory Compliance:** Complies with NOTTO and THOTA guidelines regarding next-of-kin legal consent procedures.

---

## 9. Concurrency & Conflict Prevention

In concurrent environments, two patients might attempt to book the identical doctor slot simultaneously. CarePoint addresses this using **Database Transaction Isolation and Row Locking**:
```sql
SELECT appointment_id
FROM appointments
WHERE doctor_id = %s
  AND appointment_date = %s
  AND appointment_time = %s
  AND status IN ('pending', 'confirmed')
FOR UPDATE;
```
If an active appointment exists in that slot, the transaction rolls back, preventing double booking. The slot is only committed if no conflict is detected.

---

## 10. Software Testing & Results

| Test ID | Test Scenario | Input Data | Expected Result | Actual Result | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **TC-01** | User Registration | Valid email, name, 8+ char password | User created, redirect to login | Success flash message shown | **PASS** |
| **TC-02** | Duplicate Registration | Existing registered email | Registration rejected | Warning message shown | **PASS** |
| **TC-03** | Role-Based Access Control | Patient attempting to access `/admin` | Access denied | HTTP 403 Forbidden | **PASS** |
| **TC-04** | Valid Slot Booking | Today's date, 10:00 AM doctor slot | Appointment created with status 'pending' | Booked & shown on dashboard | **PASS** |
| **TC-05** | Double Booking Conflict | Second booking on same doctor & time | Transaction rolled back | Conflict error displayed | **PASS** |
| **TC-06** | Patient Cancellation | Cancel pending future appointment | Status updated to 'cancelled' | Status updated & slot freed | **PASS** |
| **TC-07** | Doctor Status Update | Change status from 'pending' to 'confirmed' | Status updated in DB | Dashboard reflects 'confirmed' | **PASS** |
| **TC-08** | Estimated Wait Calculation| Booking slot after 2 confirmed patients | Patients ahead = 2, wait = 30 mins | Correct queue metrics shown | **PASS** |
| **TC-09** | Medicine Low-Stock Alert | Item with quantity $\le 10$ units | Highlighted as low stock badge | Warning banner displayed | **PASS** |
| **TC-10** | Medicine Expiry Flagging | Batch with expiry date in the past | Flagged as 'Expired', disposal option | Red badge & alert shown | **PASS** |
| **TC-11** | Bed Surge Capacity Gauge | ICU/Emergency occupancy at $80\%$ | Surge state: 'Elevated Census (Amber)'| Alert reflected accurately | **PASS** |
| **TC-12** | AI Bed Allocation Match | Severity 4, Age 55, Emergency Cardiology | Recommends ICU/CCU bed with match $>95\%$ | ICU-03 recommended (98% match) | **PASS** |
| **TC-13** | AI Stay (LOS) Forecast | Age 54, Severity 3, Emergency Cardiology | Predicted stay $\sim 4.0\text{--}4.5$ days | Estimated discharge calculated | **PASS** |
| **TC-14** | Organ Donor Registration | Name, blood group, organs, consent | Generates `ODR-YYYYMMDD-XXXX` card | Digital card view rendered | **PASS** |


## 11. Limitations & Future Scope

### 11.1 Limitations
- Currently relies on client-side browser polling or page refreshes rather than WebSockets for instantaneous real-time sync.
- Payment gateway integration is not yet enabled; consultations are settled on-premises.

### 11.2 Future Scope
1. **SMS & Email Notifications:** Integration with Twilio / SendGrid for appointment confirmation and reminder alerts.
2. **Telemedicine:** WebRTC integration for secure video consultations directly within the portal.
3. **Electronic Health Records (EHR):** Digital prescription uploads and diagnostic lab test reports.
4. **Online Payments:** Integration with Stripe or Razorpay for advance consultation fee collection.

---

## 12. Conclusion

The **CarePoint Hospital Appointment & Management System** successfully provides an end-to-end digital solution for outpatient hospital management. By eliminating paper-based logs, safeguarding against double-booking conflicts through transaction locks, and offering queue transparency through wait-time estimations, the system delivers tangible benefits to hospital administrators, healthcare professionals, and patients.

---

## 13. References
1. Grinberg, M. (2018). *Flask Web Development: Developing Web Applications with Python*. O'Reilly Media.
2. MySQL 8.0 Reference Manual: *InnoDB Locking and Transaction Model*. Oracle Corporation.
3. World Health Organization (WHO): *Guidelines on Outpatient Appointment Systems and Queue Management*.
4. Bootstrap 5 Documentation: *Responsive Components and Grid Layouts* (https://getbootstrap.com).

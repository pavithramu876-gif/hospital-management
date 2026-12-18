# CarePoint Hospital Appointment & Management System
## Mini-Project Documentation & Academic Report

> [!NOTE]
> This report has been formatted according to standard college mini-project guidelines and saved directly to your workspace at [PROJECT_REPORT.md](file:///c:/Users/HP/hospital_management/PROJECT_REPORT.md).

---

### **Quick Project Summary**
| Attribute | Detail |
| :--- | :--- |
| **System Name** | CarePoint Hospital Appointment & Management System |
| **Backend** | Python Flask 3.1.3 |
| **Database** | MySQL (InnoDB) with automatic local SQLite fallback |
| **Frontend** | HTML5, CSS3, JavaScript (Fetch API), Bootstrap 5 |
| **Security** | Role-Based Access Control (RBAC), Werkzeug `scrypt` hashing |
| **Key Innovations** | Concurrency Conflict Prevention (`FOR UPDATE`), Live Estimated Queue Delay |

---

## Table of Contents
1. [Abstract](#1-abstract)
2. [Introduction & Problem Statement](#2-introduction--problem-statement)
3. [Existing System vs. Proposed System](#3-existing-system-vs-proposed-system)
4. [System Objectives & Scope](#4-system-objectives--scope)
5. [System Requirements Specification (SRS)](#5-system-requirements-specification-srs)
6. [System Architecture](#6-system-architecture)
7. [Database Design & Data Dictionary](#7-database-design--data-dictionary)
8. [Module Descriptions](#8-module-descriptions)
9. [Concurrency & Conflict Prevention Mechanism](#9-concurrency--conflict-prevention-mechanism)
10. [Dynamic Estimated Wait-Time Algorithm](#10-dynamic-estimated-wait-time-algorithm)
11. [Testing & Verification Results](#11-testing--verification-results)
12. [Limitations & Future Enhancements](#12-limitations--future-enhancements)
13. [Conclusion & References](#13-conclusion--references)

---

## 1. Abstract
The **CarePoint Hospital Appointment & Management System** is a full-stack outpatient management application created to digitize hospital doctor schedules, patient appointment bookings, and queue handling. Using a multi-role architecture (Patients, Doctors, and Administrators), the system solves scheduling bottlenecks, eliminates double-booking errors via database row locks, and estimates wait times for patients.

---

## 2. Introduction & Problem Statement
Manual appointment scheduling in clinics leads to:
* Congested hospital waiting rooms and unpredictable delays.
* Inefficient doctor roster utilization.
* Double-booking errors due to manual data recording.
* Lack of centralized reporting metrics for hospital administration.

The CarePoint system digitizes this workflow through a responsive 24/7 self-service portal with role-based access.

---

## 3. Existing System vs. Proposed System

| Feature / Metric | Existing (Manual) System | CarePoint Hospital System |
| :--- | :--- | :--- |
| **Booking Mechanism** | In-person walk-ins or phone calls | 24/7 self-service online portal |
| **Double Booking Risk** | High (human error) | Prevented via DB transaction row locks |
| **Queue Visibility** | None; patients wait blindly | Real-time queue position & wait delay estimation |
| **Doctor Availability** | Paper schedules | Dynamic schedule creation by doctors |
| **Security** | Vulnerable paper registers | Encrypted passwords (`scrypt`) & RBAC |
| **Admin Reporting** | Manual tallying | Live KPI dashboard & master appointment ledger |

---

## 4. System Objectives & Scope
* **Automate Scheduling:** Provide self-service booking across departments.
* **Guarantee Slot Integrity:** Prevent conflicting appointments for the same doctor slot.
* **Improve Patient Experience:** Provide queue position and expected wait times.
* **Empower Doctors:** Allow medical staff to manage availability and appointment status.
* **Centralize Administration:** Offer real-time insights into hospital operations.

---

## 5. System Requirements Specification (SRS)

### Hardware Requirements
* **Server:** Dual-core 2.0 GHz CPU, 2 GB RAM minimum, 500 MB disk space.
* **Client:** Any standard computer, tablet, or smartphone with an HTML5 browser.

### Software Requirements
* **Operating System:** Windows 10/11, macOS, Linux
* **Backend:** Python 3.10+, Flask 3.1+
* **Database:** MySQL 8.0+ / SQLite 3 (dual-engine compatibility)
* **Frontend:** HTML5, CSS3, JavaScript, Bootstrap 5.3 CDN
* **Libraries:** `Flask`, `mysql-connector-python`, `Werkzeug`

---

## 6. System Architecture

```mermaid
graph TD
    Client["Client Browser<br/>(HTML5 / Bootstrap 5 / JS)"]
    WebRouter["Flask Web Application<br/>(app.py / Routes)"]
    AuthModule["Authentication & RBAC<br/>(Session & scrypt Hash)"]
    WaitAlgo["Estimated Wait Time Engine<br/>(calculate_estimated_wait)"]
    DBLayer["Dual DB Layer (config.py)<br/>MySQL Connector / SQLite Fallback"]
    Database[("Relational Database<br/>(hospital_db / hospital.db)")]

    Client -->|HTTP Requests / JSON API| WebRouter
    WebRouter --> AuthModule
    WebRouter --> WaitAlgo
    WebRouter --> DBLayer
    DBLayer --> Database
```

---

## 7. Database Design & Data Dictionary

### Entity-Relationship Structure
```mermaid
erDiagram
    USERS ||--o| DOCTORS : "extends (role='doctor')"
    USERS ||--o{ APPOINTMENTS : "books (role='patient')"
    DEPARTMENTS ||--o{ DOCTORS : "categorizes"
    DOCTORS ||--o{ DOCTOR_AVAILABILITY : "defines"
    DOCTORS ||--o{ APPOINTMENTS : "attends"

    USERS {
        int user_id PK
        string full_name
        string email UK
        string password_hash
        enum role "patient, doctor, admin"
        string phone
    }

    DEPARTMENTS {
        int department_id PK
        string department_name UK
        text description
    }

    DOCTORS {
        int doctor_id PK
        int user_id FK
        int department_id FK
        string qualification
        decimal consultation_fee
        int experience_years
    }

    DOCTOR_AVAILABILITY {
        int availability_id PK
        int doctor_id FK
        date available_date
        time start_time
        time end_time
        int slot_duration_mins
    }

    APPOINTMENTS {
        int appointment_id PK
        int patient_id FK
        int doctor_id FK
        date appointment_date
        time appointment_time
        enum status "pending, confirmed, rejected, completed, cancelled"
    }
```

---

## 8. Module Descriptions

### 1. Authentication & Role-Based Access Control (RBAC)
* Secure registration, validation, and login.
* Sensitive passwords hashed using `scrypt`.
* Protected views enforced using custom Python decorators:
  * `@login_required`
  * `@role_required("patient")`, `@role_required("doctor")`, `@role_required("admin")`

### 2. Patient Module
* Search doctors by clinical specialty or doctor name.
* View available doctor dates, consultation fees, and profile bios.
* Real-time slot booking with live queue estimates.
* Self-service cancellation for pending or confirmed appointments.

### 3. Doctor Module
* Personalized dashboard showing scheduled patient queues.
* Dynamic availability management: add/delete consultation dates and time windows.
* Status management: accept (`confirmed`), decline (`rejected`), or close (`completed`) patient appointments.

### 4. Administrator Module
* Hospital overview metrics: registered patients, doctors, appointments, departments.
* Master appointment ledger across all departments.
* Department catalog management (create and describe clinical departments).

---

## 9. Concurrency & Conflict Prevention Mechanism
To prevent simultaneous double-booking of the same doctor slot:
1. When a patient submits a booking request, a database transaction is opened.
2. A row-level lock (`SELECT ... FOR UPDATE`) checks if an active appointment already exists for `(doctor_id, appointment_date, appointment_time)`.
3. If an existing active appointment is detected, the transaction rolls back immediately and notifies the patient.
4. If the slot is vacant, the appointment is inserted and committed atomically.

---

## 10. Dynamic Estimated Wait-Time Algorithm
```python
def calculate_estimated_wait(doctor_id, appt_date, appt_time, avg_duration_mins=15):
    # Counts appointments ahead of the current patient on the same day
    # delay = patients_ahead * avg_duration_mins
```
This formula is computed both during slot browsing (via the `/api/doctor-slots/<id>` REST API) and when viewing booked appointments on the Patient Dashboard.

---

## 11. Testing & Verification Results

| Test ID | Scenario | Expected Result | Actual Result | Status |
| :--- | :--- | :--- | :--- | :--- |
| **TC-01** | Account Registration | Account created, password hashed | Success | **PASS** |
| **TC-02** | Duplicate Email Signup | Warning displayed | Warning displayed | **PASS** |
| **TC-03** | Unauthorized Role Access | HTTP 403 Forbidden | Access denied | **PASS** |
| **TC-04** | Normal Slot Booking | Appointment saved as 'pending' | Saved & visible | **PASS** |
| **TC-05** | Double Booking Race Condition| Transaction rollback with conflict alert | Conflict prevented | **PASS** |
| **TC-06** | Appointment Cancellation | Status changed to 'cancelled' | Status updated | **PASS** |
| **TC-07** | Doctor Status Update | Status updated to 'confirmed'/'completed'| Database updated | **PASS** |
| **TC-08** | Estimated Wait Calculation | Queue position & delay displayed | Correctly calculated | **PASS** |

---

## 12. Conclusion & References
The CarePoint Hospital Appointment & Management System delivers an efficient, reliable, and user-friendly platform for outpatient healthcare management. By unifying patient booking, doctor timetables, and administrative analytics, the system eliminates traditional scheduling bottlenecks and enhances the hospital experience for both patients and staff.

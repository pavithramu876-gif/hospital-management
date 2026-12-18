"""
Pure-Python PDF 1.4 Generator for CarePoint Hospital
Generates clean, standards-compliant downloadable PDFs without external dependencies.
"""

from datetime import datetime


def _escape_pdf_text(text: str) -> str:
    """Escape special characters for PDF literal strings and normalize non-ASCII."""
    safe = (
        str(text or "")
        .replace("\u20b9", "Rs. ")
        .replace("\u2013", "-")
        .replace("\u2014", "-")
        .replace("\u2022", "*")
        .encode("latin-1", "replace")
        .decode("latin-1")
    )
    return safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _wrap_text(text: str, max_chars: int = 78) -> list[str]:
    words = str(text or "").split()
    if not words:
        return ["-"]
    lines = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word[:max_chars]
    if current:
        lines.append(current)
    return lines


def _build_pdf_bytes(commands: list[str]) -> bytes:
    """Assemble a single-page A4 PDF document from content-stream commands."""
    stream_data = "\n".join(commands).encode("latin-1", "replace")
    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            b"/Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>\nendobj\n"
        ),
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>\nendobj\n",
        (
            f"6 0 obj\n<< /Length {len(stream_data)} >>\nstream\n".encode("latin-1")
            + stream_data
            + b"\nendstream\nendobj\n"
        ),
    ]

    buffer = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(buffer))
        buffer.extend(obj)

    xref_pos = len(buffer)
    buffer.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
    buffer.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buffer.extend(f"{off:010d} 00000 n \n".encode("latin-1"))

    buffer.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("latin-1")
    )
    return bytes(buffer)


def generate_appointment_confirmation_pdf(appt: dict) -> bytes:
    """Create a downloadable PDF confirmation slip for a patient appointment."""
    cmds = []

    # Top Navy Banner
    cmds.append("0.043 0.145 0.271 rg 0 742 595 100 re f")
    cmds.append("0.051 0.580 0.533 rg 0 738 595 4 re f")

    # Header Title
    cmds.append("BT 1 1 1 rg /F2 20 Tf 42 798 Td (CAREPOINT HOSPITAL & HEALTH SYSTEM) Tj ET")
    cmds.append("BT 0.80 0.88 0.96 rg /F1 10 Tf 42 778 Td (Official Appointment Confirmation Slip) Tj ET")
    cmds.append("BT 0.80 0.88 0.96 rg /F1 9 Tf 42 760 Td (Helpline: +91 (800) 456-7890  |  care@carepointhospital.org  |  402 Health Avenue, Medical City) Tj ET")

    # Summary Badge Row
    appt_id_label = f"APPOINTMENT #CP-{int(appt['appointment_id']):04d}"
    status_label = str(appt.get("status", "pending")).upper()
    cmds.append("0.945 0.961 0.976 rg 42 680 511 42 re f")
    cmds.append("0.82 0.86 0.91 RG 0.8 w 42 680 511 42 re S")
    cmds.append(f"BT 0.043 0.145 0.271 rg /F2 12 Tf 56 700 Td ({_escape_pdf_text(appt_id_label)}) Tj ET")
    cmds.append(f"BT 0.051 0.580 0.533 rg /F2 11 Tf 410 700 Td (STATUS: {_escape_pdf_text(status_label)}) Tj ET")

    def add_section_heading(y_pos: int, title: str):
        cmds.append(f"BT 0.043 0.145 0.271 rg /F2 12 Tf 42 {y_pos} Td ({_escape_pdf_text(title)}) Tj ET")
        cmds.append(f"0.051 0.580 0.533 RG 1.2 w 42 {y_pos - 6} m 553 {y_pos - 6} l S")

    def add_field(y_pos: int, label: str, value: str, x_label: int = 42, x_val: int = 190):
        cmds.append(f"BT 0.39 0.45 0.55 rg /F2 10 Tf {x_label} {y_pos} Td ({_escape_pdf_text(label)}) Tj ET")
        cmds.append(f"BT 0.06 0.09 0.16 rg /F1 10 Tf {x_val} {y_pos} Td ({_escape_pdf_text(value)}) Tj ET")

    # Patient Details
    add_section_heading(650, "PATIENT INFORMATION")
    add_field(626, "Patient ID:", f"PAT-{int(appt['patient_id']):04d}")
    add_field(606, "Patient Name:", appt.get("patient_name", "-"))
    add_field(586, "Contact Number:", appt.get("patient_phone") or "Not provided")
    add_field(566, "Email Address:", appt.get("patient_email") or "-")

    # Appointment Details
    add_section_heading(530, "CONSULTATION SCHEDULE")
    add_field(506, "Consulting Doctor:", appt.get("doctor_display_name", appt.get("doctor_name", "-")))
    add_field(486, "Department:", appt.get("department_name", "-"))
    add_field(466, "Qualification:", appt.get("qualification", "-"))
    add_field(446, "Appointment Date:", appt.get("formatted_date", str(appt.get("appointment_date", "-"))))
    add_field(426, "Appointment Time:", appt.get("formatted_time", str(appt.get("appointment_time", "-"))))
    add_field(406, "Consultation Fee:", f"Rs. {float(appt.get('consultation_fee', 0)):.2f}")

    # Reason & Queue
    add_section_heading(370, "VISIT DETAILS & VERIFICATION")
    y = 346
    cmds.append("BT 0.39 0.45 0.55 rg /F2 10 Tf 42 346 Td (Reason for Visit:) Tj ET")
    for line in _wrap_text(appt.get("reason") or "General Consultation", 62)[:4]:
        cmds.append(f"BT 0.06 0.09 0.16 rg /F1 10 Tf 190 {y} Td ({_escape_pdf_text(line)}) Tj ET")
        y -= 16

    y -= 6
    if appt.get("qr_token"):
        add_field(y, "Pass Verification Code:", appt["qr_token"])
        y -= 20
    if appt.get("estimated_wait_mins") is not None and appt.get("status") in ("pending", "confirmed"):
        add_field(y, "Estimated Queue Wait:", f"~{appt['estimated_wait_mins']} mins ({appt.get('patients_ahead', 0)} ahead)")
        y -= 20

    # Instructions Box
    cmds.append("0.945 0.961 0.976 rg 42 150 511 92 re f")
    cmds.append("0.82 0.86 0.91 RG 0.8 w 42 150 511 92 re S")
    cmds.append("BT 0.043 0.145 0.271 rg /F2 10 Tf 56 222 Td (CHECK-IN INSTRUCTIONS) Tj ET")
    instructions = [
        "1. Please arrive at the OPD reception 15 minutes prior to your scheduled slot.",
        "2. Present this confirmation slip or your digital QR Appointment Pass at reception.",
        "3. Bring prior medical reports, lab results, and current medication list if applicable.",
    ]
    iy = 202
    for item in instructions:
        cmds.append(f"BT 0.28 0.33 0.41 rg /F1 9 Tf 56 {iy} Td ({_escape_pdf_text(item)}) Tj ET")
        iy -= 16

    # Footer
    generated_at = datetime.now().strftime("%d %b %Y, %I:%M %p")
    cmds.append("0.85 0.88 0.92 RG 0.6 w 42 74 m 553 74 l S")
    cmds.append(f"BT 0.45 0.52 0.60 rg /F1 8 Tf 42 56 Td (Generated on {generated_at} | CarePoint Hospital Patient Portal) Tj ET")
    cmds.append("BT 0.45 0.52 0.60 rg /F1 8 Tf 415 56 Td (Document ID: CP-CONF-2026) Tj ET")

    return _build_pdf_bytes(cmds)


def generate_medical_record_pdf(record: dict, patient: dict) -> bytes:
    """Create a downloadable PDF summary for a medical record / lab report."""
    cmds = []

    cmds.append("0.043 0.145 0.271 rg 0 742 595 100 re f")
    cmds.append("0.051 0.580 0.533 rg 0 738 595 4 re f")
    cmds.append("BT 1 1 1 rg /F2 20 Tf 42 798 Td (CAREPOINT HOSPITAL & HEALTH SYSTEM) Tj ET")
    cmds.append("BT 0.80 0.88 0.96 rg /F1 10 Tf 42 778 Td (Clinical Medical Record & Diagnostic Report) Tj ET")
    cmds.append("BT 0.80 0.88 0.96 rg /F1 9 Tf 42 760 Td (Helpline: +91 (800) 456-7890  |  care@carepointhospital.org) Tj ET")

    cmds.append("BT 0.043 0.145 0.271 rg /F2 12 Tf 42 706 Td (PATIENT & RECORD DETAILS) Tj ET")
    cmds.append("0.051 0.580 0.533 RG 1.2 w 42 700 m 553 700 l S")

    fields = [
        ("Record ID:", f"REC-{int(record['record_id']):04d}"),
        ("Record Type:", record.get("record_type", "Medical Record")),
        ("Report Title:", record.get("title", "-")),
        ("Report Date:", str(record.get("report_date", "-"))[:10]),
        ("Patient Name:", f"{patient.get('full_name', '-')} (PAT-{int(patient['user_id']):04d})"),
        ("Blood Group:", patient.get("blood_group") or "Not specified"),
        ("Doctor / Author:", record.get("doctor_name") or record.get("uploaded_by") or "CarePoint Clinical Team"),
    ]
    y = 676
    for label, val in fields:
        cmds.append(f"BT 0.39 0.45 0.55 rg /F2 10 Tf 42 {y} Td ({_escape_pdf_text(label)}) Tj ET")
        cmds.append(f"BT 0.06 0.09 0.16 rg /F1 10 Tf 180 {y} Td ({_escape_pdf_text(val)}) Tj ET")
        y -= 22

    y -= 10
    cmds.append(f"BT 0.043 0.145 0.271 rg /F2 12 Tf 42 {y} Td (CLINICAL FINDINGS & NOTES) Tj ET")
    cmds.append(f"0.051 0.580 0.533 RG 1.2 w 42 {y - 6} m 553 {y - 6} l S")
    y -= 28

    for line in _wrap_text(record.get("description") or "No additional clinical summary recorded.", 78):
        if y < 90:
            break
        cmds.append(f"BT 0.12 0.16 0.22 rg /F1 10 Tf 42 {y} Td ({_escape_pdf_text(line)}) Tj ET")
        y -= 16

    generated_at = datetime.now().strftime("%d %b %Y, %I:%M %p")
    cmds.append("0.85 0.88 0.92 RG 0.6 w 42 74 m 553 74 l S")
    cmds.append(f"BT 0.45 0.52 0.60 rg /F1 8 Tf 42 56 Td (Generated on {generated_at} | Confidential Patient Medical Record) Tj ET")

    return _build_pdf_bytes(cmds)

"""
MySQL persistence for MedCollab AI (users, patient_cases, appointments).
Falls back gracefully to in-memory storage if MySQL is not running.
"""

import os
from typing import Any, Dict, List, Optional

_MEM_USERS = [
    {"email": "diagnostic@medcollab.ai", "password": "diag123", "role": "diagnostic", "specialty": "All", "name": "Dr. A. Sharma (Diagnostic)"},
    {"email": "cardiology@medcollab.ai", "password": "spec123", "role": "specialist", "specialty": "Cardiology", "name": "Dr. R. Patel (Cardiology)"},
    {"email": "pulmonology@medcollab.ai", "password": "spec123", "role": "specialist", "specialty": "Pulmonology", "name": "Dr. S. Iyer (Pulmonology)"},
    {"email": "endocrinology@medcollab.ai", "password": "spec123", "role": "specialist", "specialty": "Endocrinology", "name": "Dr. M. Verma (Endocrinology)"},
    {"email": "neurology@medcollab.ai", "password": "spec123", "role": "specialist", "specialty": "Neurology", "name": "Dr. K. Rao (Neurology)"},
]
_MEM_CASES: List[Dict[str, Any]] = []
_MEM_APPTS: List[Dict[str, Any]] = []


def _get_conn():
    import mysql.connector
    host = os.environ.get("MYSQL_HOST", "localhost")
    user = os.environ.get("MYSQL_USER", "root")
    password = os.environ.get("MYSQL_PASSWORD", "")
    db_name = os.environ.get("MYSQL_DB", "medcollab_db")

    conn = mysql.connector.connect(host=host, user=user, password=password)
    cur = conn.cursor()
    cur.execute(f"CREATE DATABASE IF NOT EXISTS `{db_name}`")
    cur.close()
    conn.database = db_name
    return conn


def init_db() -> bool:
    """Create tables and seed default users in MySQL. Returns True if MySQL is active."""
    try:
        conn = _get_conn()
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INT AUTO_INCREMENT PRIMARY KEY,
                email VARCHAR(120) UNIQUE NOT NULL,
                password VARCHAR(120) NOT NULL,
                role VARCHAR(32) NOT NULL,
                specialty VARCHAR(64) NOT NULL,
                name VARCHAR(120) NOT NULL
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS patient_cases (
                id INT AUTO_INCREMENT PRIMARY KEY,
                patient_id VARCHAR(64) NOT NULL,
                patient_phone VARCHAR(32),
                specialty VARCHAR(64) NOT NULL,
                organ_key VARCHAR(32) NOT NULL,
                original_doc_name VARCHAR(255),
                original_doc_text LONGTEXT,
                report_html LONGTEXT,
                summary_text LONGTEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS appointments (
                id INT AUTO_INCREMENT PRIMARY KEY,
                patient_id VARCHAR(64) NOT NULL,
                patient_phone VARCHAR(32) NOT NULL,
                specialty VARCHAR(64) NOT NULL,
                appointment_time VARCHAR(64) NOT NULL,
                sms_status VARCHAR(64) NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        for u in _MEM_USERS:
            cur.execute(
                "INSERT IGNORE INTO users (email, password, role, specialty, name) VALUES (%s, %s, %s, %s, %s)",
                (u["email"], u["password"], u["role"], u["specialty"], u["name"]),
            )
        conn.commit()
        cur.close()
        conn.close()
        print("[MySQL] Connected and initialized medcollab_db.")
        return True
    except Exception as exc:
        print(f"[MySQL Warning] Falling back to in-memory store ({exc}).")
        return False


def register_user(email: str, password: str, role: str, specialty: str, name: str) -> Dict[str, Any]:
    """Register a new Diagnostic Doctor or Specialist account."""
    try:
        conn = _get_conn()
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO users (email, password, role, specialty, name) VALUES (%s, %s, %s, %s, %s)",
            (email, password, role, specialty, name),
        )
        conn.commit()
        cur.close()
        conn.close()
        return {"ok": True, "user": {"email": email, "role": role, "specialty": specialty, "name": name}}
    except Exception as exc:
        if any(u["email"] == email for u in _MEM_USERS):
            return {"ok": False, "error": "Email already registered"}
        _MEM_USERS.append({"email": email, "password": password, "role": role, "specialty": specialty, "name": name})
        return {"ok": True, "user": {"email": email, "role": role, "specialty": specialty, "name": name}}


def authenticate_user(email: str, password: str) -> Optional[Dict[str, Any]]:
    try:
        conn = _get_conn()
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT email, role, specialty, name FROM users WHERE email=%s AND password=%s", (email, password))
        row = cur.fetchone()
        cur.close()
        conn.close()
        return row
    except Exception:
        for u in _MEM_USERS:
            if u["email"] == email and u["password"] == password:
                return {"email": u["email"], "role": u["role"], "specialty": u["specialty"], "name": u["name"]}
        return None


def save_patient_case(case: Dict[str, Any]) -> Dict[str, Any]:
    try:
        conn = _get_conn()
        cur = conn.cursor()
        cur.execute(
            """INSERT INTO patient_cases
               (patient_id, patient_phone, specialty, organ_key, original_doc_name, original_doc_text, report_html, summary_text)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
            (
                case["patient_id"], case.get("patient_phone", ""), case["specialty"],
                case["organ_key"], case.get("original_doc_name", ""),
                case.get("original_doc_text", ""), case.get("report_html", ""),
                case.get("summary_text", ""),
            ),
        )
        conn.commit()
        case["id"] = cur.lastrowid
        cur.close()
        conn.close()
        return case
    except Exception:
        case["id"] = len(_MEM_CASES) + 1
        _MEM_CASES.insert(0, case)
        return case


def list_cases_for_specialty(specialty: str) -> List[Dict[str, Any]]:
    try:
        conn = _get_conn()
        cur = conn.cursor(dictionary=True)
        cur.execute(
            "SELECT * FROM patient_cases WHERE specialty=%s ORDER BY id DESC",
            (specialty,),
        )
        rows = cur.fetchall()
        cur.close()
        conn.close()
        return rows
    except Exception:
        return [c for c in _MEM_CASES if c["specialty"] == specialty]


def save_appointment(appt: Dict[str, Any]) -> Dict[str, Any]:
    try:
        conn = _get_conn()
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO appointments (patient_id, patient_phone, specialty, appointment_time, sms_status) VALUES (%s, %s, %s, %s, %s)",
            (appt["patient_id"], appt["patient_phone"], appt["specialty"], appt["appointment_time"], appt["sms_status"]),
        )
        conn.commit()
        appt["id"] = cur.lastrowid
        cur.close()
        conn.close()
        return appt
    except Exception:
        appt["id"] = len(_MEM_APPTS) + 1
        _MEM_APPTS.insert(0, appt)
        return appt


"""
MySQL persistence for MedCollab AI (users, patient_cases, appointments).
Falls back gracefully to in-memory storage if MySQL is not running.
"""

import os
from medcollab.db.consult_review import apply_review, review_state, recommendations
from threading import Lock
from itertools import count

_APPOINTMENT_IDS = count(1)
_MYSQL_ACTIVE = False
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
    global _MYSQL_ACTIVE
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
        cur.execute("SHOW COLUMNS FROM appointments")
        existing = {row[0] for row in cur.fetchall()}
        for column, kind in [
            ("patient_email", "VARCHAR(120)"), ("clinician_email", "VARCHAR(120)"),
            ("clinician_name", "VARCHAR(120)"), ("bring_items", "TEXT"), ("question", "TEXT"),
        ]:
            if column not in existing:
                cur.execute(f"ALTER TABLE appointments ADD COLUMN {column} {kind}")
        cur.execute("""
            CREATE TABLE IF NOT EXISTS specialist_opinions (
                id INT AUTO_INCREMENT PRIMARY KEY,
                case_id INT NOT NULL, patient_id VARCHAR(64) NOT NULL,
                sender VARCHAR(64) NOT NULL, recipient VARCHAR(64) NOT NULL,
                requested_by VARCHAR(120) NOT NULL, question TEXT NOT NULL,
                answered_by VARCHAR(120), opinion TEXT, next_steps TEXT, medication TEXT,
                UNIQUE KEY case_recipient (case_id, recipient)
            )
        """)
        cur.execute("SHOW COLUMNS FROM specialist_opinions")
        opinion_columns = {r[0] for r in cur.fetchall()}
        if "review_json" not in opinion_columns:
            cur.execute("ALTER TABLE specialist_opinions ADD COLUMN review_json LONGTEXT")
        if "plan_email" not in opinion_columns:
            cur.execute("ALTER TABLE specialist_opinions ADD COLUMN plan_email VARCHAR(120), ADD INDEX(plan_email)")
        for u in _MEM_USERS:
            cur.execute(
                "INSERT IGNORE INTO users (email, password, role, specialty, name) VALUES (%s, %s, %s, %s, %s)",
                (u["email"], u["password"], u["role"], u["specialty"], u["name"]),
            )
        conn.commit()
        cur.close()
        conn.close()
        _MYSQL_ACTIVE = True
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
        if _MYSQL_ACTIVE:
            return {"ok": False, "error": "Unable to register this account"}
        if any(u["email"].lower() == email.lower() for u in _MEM_USERS):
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
            if u["email"].lower() == email.lower() and u["password"] == password:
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
    if not _MYSQL_ACTIVE:
        appt["id"] = next(_APPOINTMENT_IDS)
        _MEM_APPTS.insert(0, appt)
        return appt
    columns = ("patient_id", "patient_phone", "specialty", "appointment_time", "sms_status",
               "patient_email", "clinician_email", "clinician_name", "bring_items")
    with _get_conn() as conn, conn.cursor() as cur:
        placeholders = ", ".join(["%s"] * len(columns))
        cur.execute(f"INSERT INTO appointments ({', '.join(columns)}) VALUES ({placeholders})",
                    tuple(appt.get(key) for key in columns))
        appt["id"] = cur.lastrowid
        conn.commit()
    return appt


def visits_for(email, role, patient_id=None):
    owner = "patient_email" if role == "patient" else "clinician_email"
    if not _MYSQL_ACTIVE:
        return [v for v in _MEM_APPTS if v.get(owner) == email
                and (patient_id is None or v["patient_id"] == patient_id)]
    with _get_conn() as conn, conn.cursor(dictionary=True) as cur:
        query = f"SELECT * FROM appointments WHERE {owner}=%s"
        args = [email]
        if patient_id is not None:
            query += " AND patient_id=%s"
            args.append(patient_id)
        cur.execute(query + " ORDER BY appointment_time DESC, id DESC", args)
        return cur.fetchall()


def update_question(visit_id, email, question):
    if not _MYSQL_ACTIVE:
        for visit in _MEM_APPTS:
            if visit["id"] == visit_id and visit.get("patient_email") == email:
                visit["question"] = question
                return True
        return False
    with _get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT id FROM appointments WHERE id=%s AND patient_email=%s FOR UPDATE",
                    (visit_id, email))
        if not cur.fetchone():
            return False
        cur.execute("UPDATE appointments SET question=%s WHERE id=%s", (question, visit_id))
        conn.commit()
        return True


_opinions = []
_opinion_lock = Lock()


def opinion_case(case_id):
    if not _MYSQL_ACTIVE:
        return next((c for c in _MEM_CASES if c["id"] == case_id), None)
    with _get_conn() as conn, conn.cursor(dictionary=True) as cur:
        cur.execute("SELECT * FROM patient_cases WHERE id=%s", (case_id,))
        return cur.fetchone()


def request_opinion(case, recipient, name, question):
    fields = dict(case_id=case["id"], patient_id=case["patient_id"], sender=case["specialty"],
                  recipient=recipient, requested_by=name, question=question)
    if not _MYSQL_ACTIVE:
        with _opinion_lock:
            if any(o["case_id"] == case["id"] and o["recipient"] == recipient for o in _opinions):
                return False
            _opinions.append(dict(fields, id=len(_opinions)+1, answered_by=None))
            return True
    from mysql.connector import IntegrityError
    with _get_conn() as conn, conn.cursor() as cur:
        try:
            cur.execute("""INSERT INTO specialist_opinions
                (case_id,patient_id,sender,recipient,requested_by,question)
                VALUES (%s,%s,%s,%s,%s,%s)""", tuple(fields.values()))
        except IntegrityError as exc:
            if exc.errno == 1062:
                return False
            raise
        conn.commit()
        return True


def specialty_opinions(specialty):
    if not _MYSQL_ACTIVE:
        with _opinion_lock:
            return [dict(o) for o in reversed(_opinions) if specialty in (o["sender"], o["recipient"])]
    with _get_conn() as conn, conn.cursor(dictionary=True) as cur:
        cur.execute("SELECT * FROM specialist_opinions WHERE sender=%s OR recipient=%s ORDER BY id DESC",
                    (specialty, specialty))
        return cur.fetchall()


def answer_opinion(opinion_id, specialty, name, opinion, next_steps, medication):
    if not _MYSQL_ACTIVE:
        with _opinion_lock:
            for o in _opinions:
                if o["id"] == opinion_id and o["recipient"] == specialty and not o["answered_by"] and not review_state(o)["needs_info"]:
                    o.update(answered_by=name, opinion=opinion, next_steps=next_steps, medication=medication)
                    return True
            return False
    with _get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT review_json FROM specialist_opinions WHERE id=%s FOR UPDATE", (opinion_id,))
        row = cur.fetchone()
        if not row or review_state({"review_json": row[0]})["needs_info"]:
            return False
        cur.execute("""UPDATE specialist_opinions SET answered_by=%s, opinion=%s, next_steps=%s, medication=%s
                       WHERE id=%s AND recipient=%s AND answered_by IS NULL""",
                    (name, opinion, next_steps, medication, opinion_id, specialty))
        conn.commit()
        return cur.rowcount == 1

def change_review(opinion_id, user, data):
    if not _MYSQL_ACTIVE:
        with _opinion_lock:
            row = next((o for o in _opinions if o["id"] == opinion_id), None)
            if row is None:
                raise LookupError()
            apply_review(row, user, data)
            return
    with _get_conn() as conn, conn.cursor(dictionary=True) as cur:
        cur.execute("SELECT * FROM specialist_opinions WHERE id=%s FOR UPDATE", (opinion_id,))
        row = cur.fetchone()
        if row is None:
            raise LookupError()
        apply_review(row, user, data)
        cur.execute("UPDATE specialist_opinions SET review_json=%s, plan_email=%s WHERE id=%s",
                    (row["review_json"], row.get("plan_email"), opinion_id))
        conn.commit()


def patient_next_steps(email):
    if not _MYSQL_ACTIVE:
        with _opinion_lock:
            rows = [dict(o) for o in _opinions if o.get("plan_email") == email]
    else:
        with _get_conn() as conn, conn.cursor(dictionary=True) as cur:
            cur.execute("SELECT id, review_json FROM specialist_opinions WHERE plan_email=%s", (email,))
            rows = cur.fetchall()
    tasks = []
    for row in rows:
        for key, decision in review_state(row)["decisions"].items():
            if decision["status"] == "include":
                tasks.append(dict(id=f"{row['id']}-{key}", **decision))
    return sorted(tasks, key=lambda task: (task["due"], task["id"]))

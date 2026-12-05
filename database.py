"""
HEBAP-FDS Database Layer — Full RBAC Edition
============================================
SQLite persistence for users, roles, transactions, fraud alerts,
notifications, model logs, and reports.
"""

import sqlite3
import hashlib
import os
import json
import time
from typing import Optional, Dict, Any, List

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hebap_fds.db")

ROLES = ["customer", "fraud_analyst", "bank_admin", "sys_admin"]


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Create all tables and seed roles/default users."""
    conn = get_conn()
    c = conn.cursor()

    # --- Roles ---
    c.execute("""
        CREATE TABLE IF NOT EXISTS roles (
            id   INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL
        )
    """)
    for role in ROLES:
        c.execute("INSERT OR IGNORE INTO roles (name) VALUES (?)", (role,))

    # --- Users ---
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            username  TEXT    UNIQUE NOT NULL,
            name      TEXT    NOT NULL,
            email     TEXT    UNIQUE NOT NULL,
            phone     TEXT    DEFAULT '',
            pw_hash   TEXT    NOT NULL,
            role      TEXT    NOT NULL DEFAULT 'customer',
            is_active INTEGER NOT NULL DEFAULT 1,
            created   TEXT    NOT NULL
        )
    """)

    # --- Transactions ---
    c.execute("""
        CREATE TABLE IF NOT EXISTS transactions (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER NOT NULL,
            amount      REAL    NOT NULL,
            merchant    TEXT    NOT NULL,
            pay_mode    TEXT    NOT NULL,
            recipient   TEXT    NOT NULL,
            narration   TEXT,
            location    TEXT    DEFAULT '',
            risk_score  REAL    NOT NULL,
            decision    TEXT    NOT NULL,
            confidence  REAL    NOT NULL,
            explanation TEXT,
            top_factors TEXT,
            latency_ms  REAL,
            created_at  TEXT    NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    """)

    # --- Fraud Alerts ---
    c.execute("""
        CREATE TABLE IF NOT EXISTS fraud_alerts (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            txn_id      INTEGER NOT NULL,
            user_id     INTEGER NOT NULL,
            decision    TEXT    NOT NULL,
            risk_score  REAL    NOT NULL,
            status      TEXT    NOT NULL DEFAULT 'open',
            analyst_id  INTEGER,
            notes       TEXT    DEFAULT '',
            created_at  TEXT    NOT NULL,
            updated_at  TEXT    NOT NULL,
            FOREIGN KEY(txn_id)     REFERENCES transactions(id),
            FOREIGN KEY(user_id)    REFERENCES users(id)
        )
    """)

    # --- Notifications ---
    c.execute("""
        CREATE TABLE IF NOT EXISTS notifications (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER NOT NULL,
            txn_id      INTEGER,
            alert_id    INTEGER,
            type        TEXT    NOT NULL DEFAULT 'INFO',
            title       TEXT    NOT NULL,
            message     TEXT    NOT NULL,
            is_read     INTEGER NOT NULL DEFAULT 0,
            action      TEXT    DEFAULT '',
            created_at  TEXT    NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    """)

    # --- Model Training Logs ---
    c.execute("""
        CREATE TABLE IF NOT EXISTS model_training_logs (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            triggered_by INTEGER,
            round_num   INTEGER NOT NULL DEFAULT 0,
            accuracy    REAL,
            precision_s REAL,
            recall_s    REAL,
            f1_score    REAL,
            fpr         REAL,
            n_samples   INTEGER DEFAULT 0,
            notes       TEXT    DEFAULT '',
            created_at  TEXT    NOT NULL
        )
    """)

    # --- Reports ---
    c.execute("""
        CREATE TABLE IF NOT EXISTS reports (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            generated_by INTEGER NOT NULL,
            report_type TEXT    NOT NULL,
            title       TEXT    NOT NULL,
            summary     TEXT,
            created_at  TEXT    NOT NULL
        )
    """)

    conn.commit()

    # Seed demo users for each role if not present
    _seed_demo_users(c, conn)
    conn.close()


def _seed_demo_users(c, conn):
    demo = [
        ("customer1",   "Alice Johnson",  "alice@bank.com",    "customer"),
        ("analyst1",    "Bob Smith",      "bob@bank.com",      "fraud_analyst"),
        ("bankadmin1",  "Carol White",    "carol@bank.com",    "bank_admin"),
        ("sysadmin1",   "Dave Brown",     "dave@bank.com",     "sys_admin"),
    ]
    for username, name, email, role in demo:
        existing = c.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone()
        if not existing:
            pw_hash = _hash_pw("Demo@1234")
            c.execute(
                "INSERT INTO users (username,name,email,phone,pw_hash,role,is_active,created) VALUES (?,?,?,?,?,?,1,?)",
                (username, name, email, "", pw_hash, role, time.strftime("%Y-%m-%dT%H:%M:%SZ"))
            )
    conn.commit()


# ─── Password helpers ───────────────────────────────────────────────────────

def _hash_pw(password: str, salt: bytes = None):
    if salt is None:
        salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200_000)
    return salt.hex() + ":" + dk.hex()


def _verify_pw(password: str, stored: str) -> bool:
    try:
        salt_hex, dk_hex = stored.split(":")
        salt = bytes.fromhex(salt_hex)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200_000)
        return dk.hex() == dk_hex
    except Exception:
        return False


# ─── Auth ────────────────────────────────────────────────────────────────────

def register_user(username: str, name: str, email: str, password: str, role: str = "customer", phone: str = "") -> Dict:
    if role not in ROLES:
        role = "customer"
    conn = get_conn()
    c = conn.cursor()
    try:
        pw_hash = _hash_pw(password)
        c.execute(
            "INSERT INTO users (username,name,email,phone,pw_hash,role,is_active,created) VALUES (?,?,?,?,?,?,1,?)",
            (username.lower(), name, email.lower(), phone, pw_hash, role, time.strftime("%Y-%m-%dT%H:%M:%SZ"))
        )
        conn.commit()
        user_id = c.lastrowid
        return {"ok": True, "user_id": user_id, "name": name, "username": username.lower(), "role": role}
    except sqlite3.IntegrityError as e:
        if "username" in str(e):
            return {"ok": False, "error": "Username already taken"}
        return {"ok": False, "error": "Email already registered"}
    finally:
        conn.close()


def login_user(username: str, password: str) -> Dict:
    conn = get_conn()
    c = conn.cursor()
    row = c.execute(
        "SELECT id,name,username,email,phone,pw_hash,role,is_active FROM users WHERE username=?",
        (username.lower(),)
    ).fetchone()
    conn.close()
    if not row:
        return {"ok": False, "error": "User not found"}
    if not row["is_active"]:
        return {"ok": False, "error": "Account is deactivated"}
    if not _verify_pw(password, row["pw_hash"]):
        return {"ok": False, "error": "Incorrect password"}
    return {
        "ok": True,
        "user_id":  row["id"],
        "name":     row["name"],
        "username": row["username"],
        "email":    row["email"],
        "phone":    row["phone"],
        "role":     row["role"],
    }


# ─── User management (admin) ─────────────────────────────────────────────────

def get_all_users() -> List[Dict]:
    conn = get_conn()
    rows = conn.execute(
        "SELECT id,username,name,email,phone,role,is_active,created FROM users ORDER BY id"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def update_user_role(user_id: int, role: str) -> bool:
    if role not in ROLES:
        return False
    conn = get_conn()
    conn.execute("UPDATE users SET role=? WHERE id=?", (role, user_id))
    conn.commit()
    conn.close()
    return True


def update_user_active(user_id: int, is_active: bool) -> bool:
    conn = get_conn()
    conn.execute("UPDATE users SET is_active=? WHERE id=?", (1 if is_active else 0, user_id))
    conn.commit()
    conn.close()
    return True


# ─── Transactions ─────────────────────────────────────────────────────────

def save_transaction(user_id: int, txn: Dict, result: Dict, latency_ms: float) -> int:
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        INSERT INTO transactions
          (user_id, amount, merchant, pay_mode, recipient, narration, location,
           risk_score, decision, confidence, explanation, top_factors, latency_ms, created_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, (
        user_id,
        txn.get("amount", 0),
        txn.get("merchant", ""),
        txn.get("pay_mode", "card"),
        txn.get("recipient", ""),
        txn.get("narration", ""),
        txn.get("location", ""),
        result.get("risk_score", 0),
        result.get("decision", "ALLOW"),
        result.get("confidence", 0),
        result.get("explanation", ""),
        json.dumps(result.get("top_factors", [])),
        latency_ms,
        time.strftime("%Y-%m-%dT%H:%M:%SZ"),
    ))
    conn.commit()
    txn_id = c.lastrowid
    conn.close()
    return txn_id


def get_history(user_id: int, limit: int = 50) -> List[Dict]:
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM transactions WHERE user_id=? ORDER BY id DESC LIMIT ?",
        (user_id, limit)
    ).fetchall()
    conn.close()
    return _parse_txn_rows(rows)


def get_all_transactions(limit: int = 200, decision_filter: str = None, search: str = None) -> List[Dict]:
    conn = get_conn()
    query = """
        SELECT t.*, u.name as user_name, u.username, u.role
        FROM transactions t
        LEFT JOIN users u ON t.user_id = u.id
        WHERE 1=1
    """
    params = []
    if decision_filter and decision_filter in ("BLOCK", "FLAG", "ALLOW"):
        query += " AND t.decision=?"
        params.append(decision_filter)
    if search:
        query += " AND (t.merchant LIKE ? OR t.recipient LIKE ? OR u.name LIKE ?)"
        s = f"%{search}%"
        params.extend([s, s, s])
    query += " ORDER BY t.id DESC LIMIT ?"
    params.append(limit)
    rows = conn.execute(query, params).fetchall()
    conn.close()
    result = []
    for r in rows:
        d = dict(r)
        try:
            d["top_factors"] = json.loads(d["top_factors"] or "[]")
        except Exception:
            d["top_factors"] = []
        result.append(d)
    return result


def _parse_txn_rows(rows) -> List[Dict]:
    result = []
    for r in rows:
        d = dict(r)
        try:
            d["top_factors"] = json.loads(d["top_factors"] or "[]")
        except Exception:
            d["top_factors"] = []
        result.append(d)
    return result


def get_aggregate_stats(user_id: int = None) -> Dict:
    conn = get_conn()
    if user_id:
        where = "WHERE user_id=?"
        params = (user_id,)
    else:
        where = ""
        params = ()
    row = conn.execute(f"""
        SELECT
            COUNT(*)                                         AS total,
            SUM(CASE WHEN decision='BLOCK' THEN 1 ELSE 0 END) AS blocked,
            SUM(CASE WHEN decision='FLAG'  THEN 1 ELSE 0 END) AS flagged,
            SUM(CASE WHEN decision='ALLOW' THEN 1 ELSE 0 END) AS allowed,
            AVG(risk_score)                                  AS avg_risk,
            AVG(latency_ms)                                  AS avg_lat,
            MAX(latency_ms)                                  AS max_lat,
            SUM(amount)                                      AS total_amount
        FROM transactions {where}
    """, params).fetchone()
    conn.close()
    d = dict(row)
    return {k: (v or 0) for k, v in d.items()}


# ─── Fraud Alerts ─────────────────────────────────────────────────────────

def create_fraud_alert(txn_id: int, user_id: int, decision: str, risk_score: float) -> int:
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ")
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        INSERT INTO fraud_alerts (txn_id, user_id, decision, risk_score, status, created_at, updated_at)
        VALUES (?,?,?,?,'open',?,?)
    """, (txn_id, user_id, decision, risk_score, now, now))
    conn.commit()
    alert_id = c.lastrowid
    conn.close()
    return alert_id


def get_fraud_alerts(status: str = None, limit: int = 100) -> List[Dict]:
    conn = get_conn()
    query = """
        SELECT fa.*, u.name as user_name, u.username, u.email,
               t.amount, t.merchant, t.pay_mode, t.recipient,
               t.narration, t.explanation, t.top_factors, t.created_at as txn_time
        FROM fraud_alerts fa
        LEFT JOIN users u ON fa.user_id = u.id
        LEFT JOIN transactions t ON fa.txn_id = t.id
        WHERE 1=1
    """
    params = []
    if status:
        query += " AND fa.status=?"
        params.append(status)
    query += " ORDER BY fa.id DESC LIMIT ?"
    params.append(limit)
    rows = conn.execute(query, params).fetchall()
    conn.close()
    result = []
    for r in rows:
        d = dict(r)
        try:
            d["top_factors"] = json.loads(d["top_factors"] or "[]")
        except Exception:
            d["top_factors"] = []
        result.append(d)
    return result


def update_alert_status(alert_id: int, status: str, analyst_id: int, notes: str = "") -> bool:
    valid = ("open", "investigating", "resolved", "false_positive")
    if status not in valid:
        return False
    conn = get_conn()
    conn.execute(
        "UPDATE fraud_alerts SET status=?, analyst_id=?, notes=?, updated_at=? WHERE id=?",
        (status, analyst_id, notes, time.strftime("%Y-%m-%dT%H:%M:%SZ"), alert_id)
    )
    conn.commit()
    conn.close()
    return True


# ─── Notifications ────────────────────────────────────────────────────────

def create_notification(user_id: int, title: str, message: str,
                        notif_type: str = "INFO", txn_id: int = None,
                        alert_id: int = None, action: str = "") -> int:
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        INSERT INTO notifications (user_id, txn_id, alert_id, type, title, message, is_read, action, created_at)
        VALUES (?,?,?,?,?,?,0,?,?)
    """, (user_id, txn_id, alert_id, notif_type, title, message, action,
          time.strftime("%Y-%m-%dT%H:%M:%SZ")))
    conn.commit()
    notif_id = c.lastrowid
    conn.close()
    return notif_id


def get_notifications(user_id: int, unread_only: bool = False) -> List[Dict]:
    conn = get_conn()
    query = "SELECT * FROM notifications WHERE user_id=?"
    params = [user_id]
    if unread_only:
        query += " AND is_read=0"
    query += " ORDER BY id DESC LIMIT 50"
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def mark_notification_read(notif_id: int, user_id: int) -> bool:
    conn = get_conn()
    conn.execute(
        "UPDATE notifications SET is_read=1 WHERE id=? AND user_id=?",
        (notif_id, user_id)
    )
    conn.commit()
    conn.close()
    return True


def get_unread_count(user_id: int) -> int:
    conn = get_conn()
    row = conn.execute(
        "SELECT COUNT(*) as cnt FROM notifications WHERE user_id=? AND is_read=0",
        (user_id,)
    ).fetchone()
    conn.close()
    return row["cnt"] if row else 0


# ─── Model Training Logs ──────────────────────────────────────────────────

def save_model_log(triggered_by: int, round_num: int, accuracy: float,
                   precision_s: float, recall_s: float, f1: float, fpr: float,
                   n_samples: int = 0, notes: str = "") -> int:
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        INSERT INTO model_training_logs
          (triggered_by, round_num, accuracy, precision_s, recall_s, f1_score, fpr, n_samples, notes, created_at)
        VALUES (?,?,?,?,?,?,?,?,?,?)
    """, (triggered_by, round_num, accuracy, precision_s, recall_s, f1, fpr, n_samples, notes,
          time.strftime("%Y-%m-%dT%H:%M:%SZ")))
    conn.commit()
    log_id = c.lastrowid
    conn.close()
    return log_id


def get_model_logs(limit: int = 30) -> List[Dict]:
    conn = get_conn()
    rows = conn.execute("""
        SELECT ml.*, u.name as triggered_by_name
        FROM model_training_logs ml
        LEFT JOIN users u ON ml.triggered_by = u.id
        ORDER BY ml.id DESC LIMIT ?
    """, (limit,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]

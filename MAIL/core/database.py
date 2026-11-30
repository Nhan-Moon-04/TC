import os
import sqlite3
import json
import base64
from pathlib import Path
from typing import Optional, List, Dict, Any

DEFAULT_DB_DIR = Path(os.getenv("LOCALAPPDATA", str(Path.home()))) / "HiepLoiMail"
DEFAULT_DB_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DEFAULT_DB_DIR / "hieploi_mail.db"

def get_connection():
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_connection()
    cursor = conn.cursor()
    
    # Bảng tài khoản
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS accounts (
        id INTEGER PRIMARY KEY CHECK (id = 1),
        account_type TEXT NOT NULL DEFAULT 'custom',
        host TEXT NOT NULL DEFAULT 'imap.hieploivn.com',
        port INTEGER NOT NULL DEFAULT 143,
        username TEXT NOT NULL,
        password_enc TEXT NOT NULL,
        security TEXT NOT NULL DEFAULT 'None',
        smtp_host TEXT NOT NULL DEFAULT '',
        smtp_port INTEGER NOT NULL DEFAULT 587,
        smtp_security TEXT NOT NULL DEFAULT 'STARTTLS',
        check_interval INTEGER NOT NULL DEFAULT 20,
        auto_login INTEGER NOT NULL DEFAULT 1,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # Migration: thêm cột mới nếu chưa tồn tại (backward compat)
    _migrate_column(cursor, "accounts", "account_type", "TEXT NOT NULL DEFAULT 'custom'")
    _migrate_column(cursor, "accounts", "smtp_host",    "TEXT NOT NULL DEFAULT ''")
    _migrate_column(cursor, "accounts", "smtp_port",    "INTEGER NOT NULL DEFAULT 587")
    _migrate_column(cursor, "accounts", "smtp_security","TEXT NOT NULL DEFAULT 'STARTTLS'")
    
    # Bảng emails (metadata danh sách)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS emails (
        uid INTEGER PRIMARY KEY,
        message_id TEXT,
        subject TEXT,
        sender_name TEXT,
        sender_email TEXT,
        recipient TEXT,
        date_str TEXT,
        timestamp INTEGER,
        is_read INTEGER DEFAULT 0,
        has_attachments INTEGER DEFAULT 0,
        snippet TEXT,
        folder TEXT DEFAULT 'INBOX',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)
    _migrate_column(cursor, "emails", "folder", "TEXT DEFAULT 'INBOX'")
    _migrate_column(cursor, "emails", "is_starred", "INTEGER DEFAULT 0")
    _migrate_column(cursor, "emails", "is_deleted", "INTEGER DEFAULT 0")
    _migrate_column(cursor, "emails", "read_dirty", "INTEGER DEFAULT 0")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_emails_timestamp ON emails (timestamp DESC)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_emails_is_read ON emails (is_read)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_emails_folder ON emails (folder)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_emails_starred ON emails (is_starred)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_emails_deleted ON emails (is_deleted)")

    # Bảng nội dung chi tiết email & attachments
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS email_details (
        uid INTEGER PRIMARY KEY,
        html_body TEXT,
        text_body TEXT,
        attachments_json TEXT DEFAULT '[]',
        synced_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (uid) REFERENCES emails(uid) ON DELETE CASCADE
    )
    """)
    
    # Bảng thư nháp
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS drafts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        to_email TEXT,
        cc_email TEXT DEFAULT '',
        subject TEXT,
        body_text TEXT,
        body_html TEXT DEFAULT '',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)
    
    # Bảng cài đặt chung
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT
    )
    """)
    
    conn.commit()
    conn.close()

def _migrate_column(cursor, table: str, column: str, col_def: str):
    """Thêm cột vào bảng nếu chưa tồn tại (migration an toàn)"""
    try:
        cursor.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_def}")
    except Exception:
        pass  # Cột đã tồn tại

def save_account(host: str, port: int, username: str, password: str,
                 security: str = "None", auto_login: bool = True,
                 account_type: str = "custom",
                 smtp_host: str = "", smtp_port: int = 587, smtp_security: str = "STARTTLS"):
    conn = get_connection()
    cursor = conn.cursor()
    # Mã hóa cơ bản (base64) để tránh lộ plain text trực tiếp
    password_enc = base64.b64encode(password.encode("utf-8")).decode("utf-8")
    cursor.execute("""
        INSERT INTO accounts (id, account_type, host, port, username, password_enc, security,
                              smtp_host, smtp_port, smtp_security, auto_login)
        VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            account_type=excluded.account_type,
            host=excluded.host,
            port=excluded.port,
            username=excluded.username,
            password_enc=excluded.password_enc,
            security=excluded.security,
            smtp_host=excluded.smtp_host,
            smtp_port=excluded.smtp_port,
            smtp_security=excluded.smtp_security,
            auto_login=excluded.auto_login
    """, (account_type, host, port, username, password_enc, security,
           smtp_host, smtp_port, smtp_security, 1 if auto_login else 0))
    conn.commit()
    conn.close()

def get_account() -> Optional[Dict[str, Any]]:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM accounts WHERE id = 1")
    row = cursor.fetchone()
    conn.close()
    if not row:
        return None
    
    try:
        password = base64.b64decode(row["password_enc"].encode("utf-8")).decode("utf-8")
    except Exception:
        password = ""
    
    keys = row.keys() if hasattr(row, 'keys') else []
    return {
        "account_type": row["account_type"] if "account_type" in keys else "custom",
        "host": row["host"],
        "port": row["port"],
        "username": row["username"],
        "password": password,
        "security": row["security"],
        "smtp_host": row["smtp_host"] if "smtp_host" in keys else "",
        "smtp_port": row["smtp_port"] if "smtp_port" in keys else 587,
        "smtp_security": row["smtp_security"] if "smtp_security" in keys else "STARTTLS",
        "check_interval": row["check_interval"],
        "auto_login": bool(row["auto_login"])
    }

def clear_account():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM accounts WHERE id = 1")
    cursor.execute("DELETE FROM email_details")
    cursor.execute("DELETE FROM emails")
    conn.commit()
    conn.close()

def upsert_email_header(email_data: Dict[str, Any]):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO emails (uid, message_id, subject, sender_name, sender_email, recipient, date_str, timestamp, is_read, has_attachments, snippet)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(uid) DO UPDATE SET
            subject=excluded.subject,
            sender_name=excluded.sender_name,
            sender_email=excluded.sender_email,
            recipient=excluded.recipient,
            date_str=excluded.date_str,
            timestamp=excluded.timestamp,
            is_read=CASE WHEN emails.read_dirty = 1 THEN emails.is_read ELSE excluded.is_read END,
            has_attachments=CASE WHEN excluded.has_attachments = 1 THEN 1 ELSE emails.has_attachments END,
            snippet=CASE WHEN excluded.snippet != '' THEN excluded.snippet ELSE emails.snippet END
    """, (
        email_data["uid"],
        email_data.get("message_id", ""),
        email_data.get("subject", "(Không có tiêu đề)"),
        email_data.get("sender_name", ""),
        email_data.get("sender_email", ""),
        email_data.get("recipient", ""),
        email_data.get("date_str", ""),
        email_data.get("timestamp", 0),
        1 if email_data.get("is_read") else 0,
        1 if email_data.get("has_attachments") else 0,
        email_data.get("snippet", "")
    ))
    conn.commit()
    conn.close()

def upsert_email_detail(uid: int, html_body: str, text_body: str, attachments: List[Dict[str, Any]], snippet: str = ""):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO email_details (uid, html_body, text_body, attachments_json)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(uid) DO UPDATE SET
            html_body=excluded.html_body,
            text_body=excluded.text_body,
            attachments_json=excluded.attachments_json,
            synced_at=CURRENT_TIMESTAMP
    """, (uid, html_body, text_body, json.dumps(attachments, ensure_ascii=False)))
    if snippet:
        cursor.execute("UPDATE emails SET snippet = ? WHERE uid = ? AND (snippet IS NULL OR snippet = '')", (snippet, uid))
    conn.commit()
    conn.close()

def get_emails_list(filter_type: str = "all", search: str = "", limit: int = 100) -> List[Dict[str, Any]]:
    conn = get_connection()
    cursor = conn.cursor()
    
    query = "SELECT * FROM emails WHERE is_deleted = 0"
    params = []
    
    if filter_type == "unread":
        query += " AND is_read = 0"
    elif filter_type == "attachments":
        query += " AND has_attachments = 1"
    elif filter_type == "starred":
        query += " AND is_starred = 1"
        
    if search:
        query += " AND (subject LIKE ? OR sender_name LIKE ? OR sender_email LIKE ? OR snippet LIKE ?)"
        term = f"%{search}%"
        params.extend([term, term, term, term])
        
    query += " ORDER BY timestamp DESC, uid DESC LIMIT ?"
    params.append(limit)
    
    cursor.execute(query, params)
    rows = cursor.fetchall()
    result = [dict(r) for r in rows]
    conn.close()
    return result

def get_email_full(uid: int) -> Optional[Dict[str, Any]]:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT e.*, d.html_body, d.text_body, d.attachments_json
        FROM emails e
        LEFT JOIN email_details d ON e.uid = d.uid
        WHERE e.uid = ?
    """, (uid,))
    row = cursor.fetchone()
    conn.close()
    if not row:
        return None
    data = dict(row)
    try:
        data["attachments"] = json.loads(data.get("attachments_json") or "[]")
    except Exception:
        data["attachments"] = []
    return data

def mark_email_read(uid: int, is_read: bool = True, dirty: bool = True):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE emails SET is_read = ?, read_dirty = ? WHERE uid = ?",
        (1 if is_read else 0, 1 if dirty else 0, uid)
    )
    conn.commit()
    conn.close()

def mark_emails_read_batch(uids: List[int], is_read: bool = True, dirty: bool = True):
    if not uids:
        return
    conn = get_connection()
    cursor = conn.cursor()
    placeholders = ",".join("?" for _ in uids)
    cursor.execute(
        f"UPDATE emails SET is_read = ?, read_dirty = ? WHERE uid IN ({placeholders})",
        [1 if is_read else 0, 1 if dirty else 0, *uids]
    )
    conn.commit()
    conn.close()

def get_dirty_read_emails() -> List[Dict[str, Any]]:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT uid, is_read FROM emails WHERE read_dirty = 1")
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows

def clear_read_dirty(uids: List[int]):
    if not uids:
        return
    conn = get_connection()
    cursor = conn.cursor()
    placeholders = ",".join("?" for _ in uids)
    cursor.execute(f"UPDATE emails SET read_dirty = 0 WHERE uid IN ({placeholders})", uids)
    conn.commit()
    conn.close()

def get_known_uids(limit: int = 200) -> set:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT uid FROM emails ORDER BY uid DESC LIMIT ?", (limit,))
    rows = {int(r["uid"]) for r in cursor.fetchall()}
    conn.close()
    return rows

def update_email_flags_batch(flag_map: Dict[int, bool]):
    if not flag_map:
        return
    conn = get_connection()
    cursor = conn.cursor()
    for uid, is_read in flag_map.items():
        cursor.execute(
            "UPDATE emails SET is_read = ? WHERE uid = ? AND read_dirty = 0",
            (1 if is_read else 0, uid)
        )
    conn.commit()
    conn.close()

def toggle_email_star(uid: int, is_starred: Optional[bool] = None) -> bool:
    conn = get_connection()
    cursor = conn.cursor()
    if is_starred is None:
        cursor.execute("SELECT is_starred FROM emails WHERE uid = ?", (uid,))
        row = cursor.fetchone()
        new_val = 0 if (row and row["is_starred"]) else 1
    else:
        new_val = 1 if is_starred else 0
    cursor.execute("UPDATE emails SET is_starred = ? WHERE uid = ?", (new_val, uid))
    conn.commit()
    conn.close()
    return bool(new_val)

def get_stats() -> Dict[str, int]:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT
            COUNT(*) as total,
            SUM(CASE WHEN is_read = 0 THEN 1 ELSE 0 END) as unread,
            SUM(CASE WHEN is_starred = 1 THEN 1 ELSE 0 END) as starred
        FROM emails
        WHERE is_deleted = 0
    """)
    row = cursor.fetchone()
    conn.close()
    return {
        "total": row["total"] if row and row["total"] else 0,
        "unread": row["unread"] if row and row["unread"] else 0,
        "starred": row["starred"] if row and row["starred"] else 0,
    }

def get_latest_uid() -> int:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT MAX(uid) as max_uid FROM emails")
    row = cursor.fetchone()
    conn.close()
    if row and row["max_uid"]:
        return int(row["max_uid"])
    return 0

# ── Settings CRUD ───────────────────────────────────────────────────────

def get_setting(key: str, default: str = "") -> str:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT value FROM settings WHERE key = ?", (key,))
    row = cursor.fetchone()
    conn.close()
    return row["value"] if row and row["value"] is not None else default

def set_setting(key: str, value: str):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO settings (key, value) VALUES (?, ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value
    """, (key, str(value)))
    conn.commit()
    conn.close()

def get_all_settings() -> Dict[str, str]:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT key, value FROM settings")
    rows = {r["key"]: r["value"] for r in cursor.fetchall()}
    conn.close()
    return rows

def update_check_interval(seconds: int):
    sec = max(10, min(600, int(seconds)))
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE accounts SET check_interval = ? WHERE id = 1", (sec,))
    conn.commit()
    conn.close()

# ── Draft CRUD ──────────────────────────────────────────────────────────

def save_draft(to_email: str, subject: str, body_text: str,
               cc_email: str = "", body_html: str = "",
               draft_id: int = None) -> int:
    conn = get_connection()
    cursor = conn.cursor()
    if draft_id:
        cursor.execute("""
            UPDATE drafts SET to_email=?, cc_email=?, subject=?, body_text=?, body_html=?,
                updated_at=CURRENT_TIMESTAMP WHERE id=?
        """, (to_email, cc_email, subject, body_text, body_html, draft_id))
        conn.commit()
        conn.close()
        return draft_id
    cursor.execute("""
        INSERT INTO drafts (to_email, cc_email, subject, body_text, body_html)
        VALUES (?, ?, ?, ?, ?)
    """, (to_email, cc_email, subject, body_text, body_html))
    new_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return new_id

def get_drafts() -> List[Dict[str, Any]]:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM drafts ORDER BY updated_at DESC")
    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def delete_draft(draft_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM drafts WHERE id = ?", (draft_id,))
    conn.commit()
    conn.close()

def delete_email(uid: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE emails SET is_deleted = 1 WHERE uid = ?", (uid,))
    conn.commit()
    conn.close()

init_db()

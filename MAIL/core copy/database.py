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
        host TEXT NOT NULL DEFAULT 'imap.hieploivn.com',
        port INTEGER NOT NULL DEFAULT 143,
        username TEXT NOT NULL,
        password_enc TEXT NOT NULL,
        security TEXT NOT NULL DEFAULT 'None',
        check_interval INTEGER NOT NULL DEFAULT 20,
        auto_login INTEGER NOT NULL DEFAULT 1,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)
    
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
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_emails_timestamp ON emails (timestamp DESC)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_emails_is_read ON emails (is_read)")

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
    
    # Bảng cài đặt chung
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT
    )
    """)
    
    conn.commit()
    conn.close()

def save_account(host: str, port: int, username: str, password: str, security: str = "None", auto_login: bool = True):
    conn = get_connection()
    cursor = conn.cursor()
    # Mã hóa cơ bản (base64) để tránh lộ plain text trực tiếp
    password_enc = base64.b64encode(password.encode("utf-8")).decode("utf-8")
    cursor.execute("""
        INSERT INTO accounts (id, host, port, username, password_enc, security, auto_login)
        VALUES (1, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            host=excluded.host,
            port=excluded.port,
            username=excluded.username,
            password_enc=excluded.password_enc,
            security=excluded.security,
            auto_login=excluded.auto_login
    """, (host, port, username, password_enc, security, 1 if auto_login else 0))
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
        
    return {
        "host": row["host"],
        "port": row["port"],
        "username": row["username"],
        "password": password,
        "security": row["security"],
        "check_interval": row["check_interval"],
        "auto_login": bool(row["auto_login"])
    }

def clear_account():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM accounts WHERE id = 1")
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
            is_read=excluded.is_read,
            has_attachments=excluded.has_attachments,
            snippet=excluded.snippet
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

def upsert_email_detail(uid: int, html_body: str, text_body: str, attachments: List[Dict[str, Any]]):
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
    conn.commit()
    conn.close()

def get_emails_list(filter_type: str = "all", search: str = "", limit: int = 100) -> List[Dict[str, Any]]:
    conn = get_connection()
    cursor = conn.cursor()
    
    query = "SELECT * FROM emails WHERE 1=1"
    params = []
    
    if filter_type == "unread":
        query += " AND is_read = 0"
    elif filter_type == "attachments":
        query += " AND has_attachments = 1"
        
    if search:
        query += " AND (subject LIKE ? OR sender_name LIKE ? OR sender_email LIKE ?)"
        term = f"%{search}%"
        params.extend([term, term, term])
        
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

def mark_email_read(uid: int, is_read: bool = True):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE emails SET is_read = ? WHERE uid = ?", (1 if is_read else 0, uid))
    conn.commit()
    conn.close()

def get_stats() -> Dict[str, int]:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) as total, SUM(CASE WHEN is_read = 0 THEN 1 ELSE 0 END) as unread FROM emails")
    row = cursor.fetchone()
    conn.close()
    return {
        "total": row["total"] if row and row["total"] else 0,
        "unread": row["unread"] if row and row["unread"] else 0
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

init_db()

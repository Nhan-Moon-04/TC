import smtplib
import ssl
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

# ── Preset SMTP settings theo loại tài khoản ───────────────────────────────
ACCOUNT_PRESETS: Dict[str, Dict[str, Any]] = {
    "gmail": {
        "imap_host": "imap.gmail.com",
        "imap_port": 993,
        "imap_security": "SSL/TLS",
        "smtp_host": "smtp.gmail.com",
        "smtp_port": 587,
        "smtp_security": "STARTTLS",
        "display": "Gmail (App Password)",
        "help_url": "https://myaccount.google.com/apppasswords",
        "help_text": "Bật 2FA rồi tạo App Password tại Google Account"
    },
    "m365": {
        "imap_host": "outlook.office365.com",
        "imap_port": 993,
        "imap_security": "SSL/TLS",
        "smtp_host": "smtp.office365.com",
        "smtp_port": 587,
        "smtp_security": "STARTTLS",
        "display": "Microsoft 365 / Outlook",
        "help_url": "https://account.microsoft.com/security",
        "help_text": "Dùng App Password từ Microsoft Account Security"
    },
    "yahoo": {
        "imap_host": "imap.mail.yahoo.com",
        "imap_port": 993,
        "imap_security": "SSL/TLS",
        "smtp_host": "smtp.mail.yahoo.com",
        "smtp_port": 587,
        "smtp_security": "STARTTLS",
        "display": "Yahoo Mail",
        "help_url": "https://login.yahoo.com/myaccount/security",
        "help_text": "Tạo App Password trong Yahoo Account Security"
    },
    "zoho": {
        "imap_host": "imap.zoho.com",
        "imap_port": 993,
        "imap_security": "SSL/TLS",
        "smtp_host": "smtp.zoho.com",
        "smtp_port": 587,
        "smtp_security": "STARTTLS",
        "display": "Zoho Mail",
        "help_url": "https://accounts.zoho.com/home#security/appspecificpwd",
        "help_text": "Tạo App Specific Password trong Zoho Security"
    },
    "icloud": {
        "imap_host": "imap.mail.me.com",
        "imap_port": 993,
        "imap_security": "SSL/TLS",
        "smtp_host": "smtp.mail.me.com",
        "smtp_port": 587,
        "smtp_security": "STARTTLS",
        "display": "Apple iCloud Mail",
        "help_url": "https://appleid.apple.com/account/manage",
        "help_text": "Tạo App-Specific Password trong Apple ID"
    },
    "custom": {
        "imap_host": "",
        "imap_port": 993,
        "imap_security": "SSL/TLS",
        "smtp_host": "",
        "smtp_port": 587,
        "smtp_security": "STARTTLS",
        "display": "Tùy chỉnh (Custom IMAP)",
        "help_url": "",
        "help_text": "Nhập thủ công thông tin máy chủ IMAP/SMTP"
    }
}


class HiepLoiSmtpClient:
    """Client gửi email qua SMTP, hỗ trợ SSL/TLS và STARTTLS"""

    def __init__(self, host: str, port: int, username: str, password: str, security: str = "STARTTLS"):
        self.host = host
        self.port = int(port)
        self.username = username
        self.password = password
        self.security = security

    def send_email(
        self,
        to_email: str,
        subject: str,
        body_text: str,
        body_html: str = "",
        cc_email: str = "",
        attachments: Optional[List[str]] = None  # danh sách đường dẫn file
    ) -> Tuple[bool, str]:
        """Gửi email qua SMTP. Trả về (success, message)"""
        try:
            msg = MIMEMultipart("alternative") if not attachments else MIMEMultipart("mixed")
            msg["From"] = self.username
            msg["To"] = to_email
            msg["Subject"] = subject
            if cc_email:
                msg["Cc"] = cc_email

            # Phần nội dung text/html
            if body_text:
                msg.attach(MIMEText(body_text, "plain", "utf-8"))
            if body_html:
                msg.attach(MIMEText(body_html, "html", "utf-8"))

            # File đính kèm (nếu có)
            for file_path in (attachments or []):
                p = Path(file_path)
                if p.exists():
                    part = MIMEBase("application", "octet-stream")
                    part.set_payload(p.read_bytes())
                    encoders.encode_base64(part)
                    part.add_header(
                        "Content-Disposition",
                        "attachment",
                        filename=p.name
                    )
                    msg.attach(part)

            def _parse_addrs(raw: str) -> List[str]:
                return [a.strip() for a in (raw or "").replace(";", ",").split(",") if a.strip()]

            recipients = _parse_addrs(to_email) + _parse_addrs(cc_email)
            if not recipients:
                return False, "Chưa có địa chỉ người nhận hợp lệ."

            context = ssl.create_default_context()

            if self.security.lower() in ["ssl", "tls", "ssl/tls"]:
                with smtplib.SMTP_SSL(self.host, self.port, context=context, timeout=20) as server:
                    server.login(self.username, self.password)
                    server.sendmail(self.username, recipients, msg.as_string())
            else:
                with smtplib.SMTP(self.host, self.port, timeout=20) as server:
                    server.ehlo()
                    if self.security.lower() == "starttls":
                        server.starttls(context=context)
                        server.ehlo()
                    server.login(self.username, self.password)
                    server.sendmail(self.username, recipients, msg.as_string())

            return True, "Gửi email thành công!"

        except smtplib.SMTPAuthenticationError:
            return False, "Lỗi xác thực: Sai tên đăng nhập hoặc mật khẩu / App Password."
        except smtplib.SMTPConnectError:
            return False, f"Không thể kết nối tới {self.host}:{self.port}"
        except smtplib.SMTPRecipientsRefused:
            return False, f"Địa chỉ nhận không hợp lệ: {to_email}"
        except Exception as e:
            return False, f"Lỗi gửi email: {str(e)}"

    def test_connection(self) -> Tuple[bool, str]:
        """Kiểm tra kết nối SMTP không cần gửi thư"""
        try:
            context = ssl.create_default_context()
            if self.security.lower() in ["ssl", "tls", "ssl/tls"]:
                with smtplib.SMTP_SSL(self.host, self.port, context=context, timeout=10) as server:
                    server.login(self.username, self.password)
            else:
                with smtplib.SMTP(self.host, self.port, timeout=10) as server:
                    server.ehlo()
                    if self.security.lower() == "starttls":
                        server.starttls(context=context)
                        server.ehlo()
                    server.login(self.username, self.password)
            return True, "Kết nối SMTP thành công"
        except Exception as e:
            return False, f"Lỗi SMTP: {str(e)}"


def get_account_presets() -> Dict[str, Dict[str, Any]]:
    """Trả về toàn bộ preset cấu hình tài khoản để FE dùng"""
    return ACCOUNT_PRESETS

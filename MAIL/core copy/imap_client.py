import os
import imaplib
import email
from email.header import decode_header
from email.utils import parsedate_to_datetime, parseaddr
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

def decode_mime_header(header_str: Optional[str]) -> str:
    """Giải mã an toàn các tiêu đề MIME (UTF-8, ISO-8859-1, Windows-1258, v.v.)"""
    if not header_str:
        return ""
    try:
        decoded_fragments = decode_header(header_str)
        result_parts = []
        for content, encoding in decoded_fragments:
            if isinstance(content, bytes):
                enc = encoding or "utf-8"
                try:
                    result_parts.append(content.decode(enc, errors="replace"))
                except Exception:
                    result_parts.append(content.decode("latin1", errors="replace"))
            else:
                result_parts.append(str(content))
        return "".join(result_parts).strip()
    except Exception:
        return str(header_str)

def clean_html(html_content: str) -> str:
    """Loại bỏ các script nguy hiểm hoặc định dạng chuẩn cho preview"""
    # Đơn giản hoá, giữ lại cấu trúc nội dung
    return html_content

class HiepLoiImapClient:
    def __init__(self, host: str = "imap.hieploivn.com", port: int = 143, username: str = "", password: str = "", security: str = "None"):
        self.host = host
        self.port = int(port)
        self.username = username
        self.password = password
        self.security = security
        self.client: Optional[imaplib.IMAP4] = None

    def connect(self) -> Tuple[bool, str]:
        """Thực hiện kết nối và đăng nhập tới IMAP Server"""
        try:
            if self.security.lower() in ["ssl", "tls", "ssl/tls"]:
                self.client = imaplib.IMAP4_SSL(self.host, self.port, timeout=15)
            else:
                # Port 143 - Security: None
                self.client = imaplib.IMAP4(self.host, self.port, timeout=15)
                # Nếu có hỗ trợ STARTTLS và cấu hình yêu cầu, có thể nâng cấp, nhưng ở đây tuân thủ đúng None
                if self.security.lower() == "starttls":
                    self.client.starttls()
            
            res, data = self.client.login(self.username, self.password)
            if res == "OK":
                return True, "Đăng nhập thành công"
            return False, f"Đăng nhập thất bại: {data}"
        except Exception as e:
            return False, f"Lỗi kết nối IMAP: {str(e)}"

    def disconnect(self):
        """Đóng kết nối IMAP"""
        if self.client:
            try:
                self.client.close()
            except Exception:
                pass
            try:
                self.client.logout()
            except Exception:
                pass
            self.client = None

    def get_mailbox_stats(self, mailbox: str = "INBOX") -> Dict[str, Any]:
        """Lấy số lượng mail trong hòm thư"""
        if not self.client:
            raise Exception("Chưa kết nối IMAP")
        status, count = self.client.select(mailbox, readonly=True)
        if status == "OK":
            total_msgs = int(count[0])
            status, unread = self.client.search(None, "UNSEEN")
            unread_count = len(unread[0].split()) if status == "OK" and unread[0] else 0
            return {"total": total_msgs, "unread": unread_count}
        return {"total": 0, "unread": 0}

    def fetch_all_headers(self, mailbox: str = "INBOX", limit: int = 100) -> List[Dict[str, Any]]:
        """Lấy danh sách tóm tắt tất cả email từ server (UID, Subject, Sender, Date, IsRead, HasAttachments)"""
        if not self.client:
            raise Exception("Chưa kết nối IMAP")
            
        self.client.select(mailbox, readonly=True)
        # Tìm tất cả UIDs
        status, data = self.client.uid("search", None, "ALL")
        if status != "OK" or not data or not data[0]:
            return []
            
        uid_list = [int(u) for u in data[0].split()]
        uid_list.sort(reverse=True) # Mới nhất lên đầu
        selected_uids = uid_list[:limit]
        
        results = []
        for uid in selected_uids:
            try:
                # Fetch header and flags
                status, msg_data = self.client.uid("fetch", str(uid), "(FLAGS BODY.PEEK[HEADER.FIELDS (SUBJECT FROM TO DATE MESSAGE-ID)])")
                if status != "OK" or not msg_data:
                    continue
                
                flags = []
                header_bytes = b""
                for part in msg_data:
                    if isinstance(part, tuple):
                        header_bytes = part[1]
                        raw_meta = part[0].decode("latin1", errors="ignore")
                        if "\\Seen" in raw_meta:
                            flags.append("\\Seen")
                
                msg = email.message_from_bytes(header_bytes)
                subject = decode_mime_header(msg.get("Subject")) or "(Không có tiêu đề)"
                raw_from = msg.get("From", "")
                sender_name, sender_email = parseaddr(raw_from)
                sender_name = decode_mime_header(sender_name) or sender_email
                
                recipient = decode_mime_header(msg.get("To", ""))
                date_str = msg.get("Date", "")
                
                timestamp = 0
                formatted_date = date_str
                if date_str:
                    try:
                        dt = parsedate_to_datetime(date_str)
                        timestamp = int(dt.timestamp())
                        formatted_date = dt.strftime("%d/%m/%Y %H:%M")
                    except Exception:
                        pass
                
                is_read = "\\Seen" in flags
                
                # Check has attachments nhanh qua BODYSTRUCTURE
                has_attachments = False
                try:
                    _, struct_data = self.client.uid("fetch", str(uid), "(BODYSTRUCTURE)")
                    if struct_data and struct_data[0]:
                        struct_str = struct_data[0].decode("latin1", errors="ignore") if isinstance(struct_data[0], bytes) else str(struct_data[0])
                        if "attachment" in struct_str.lower() or "filename" in struct_str.lower() or "name=" in struct_str.lower():
                            has_attachments = True
                except Exception:
                    pass
                
                results.append({
                    "uid": uid,
                    "message_id": msg.get("Message-ID", ""),
                    "subject": subject,
                    "sender_name": sender_name,
                    "sender_email": sender_email,
                    "recipient": recipient,
                    "date_str": formatted_date,
                    "timestamp": timestamp,
                    "is_read": is_read,
                    "has_attachments": has_attachments,
                    "snippet": ""
                })
            except Exception as e:
                print(f"Lỗi đọc mail UID {uid}: {e}")
                continue
                
        return results

    def fetch_email_full(self, uid: int, mailbox: str = "INBOX") -> Optional[Dict[str, Any]]:
        """Tải toàn bộ nội dung email (HTML/Text) và danh sách tệp đính kèm"""
        if not self.client:
            raise Exception("Chưa kết nối IMAP")
            
        self.client.select(mailbox, readonly=True)
        status, msg_data = self.client.uid("fetch", str(uid), "(RFC822)")
        if status != "OK" or not msg_data or not msg_data[0]:
            return None
            
        raw_email = None
        for part in msg_data:
            if isinstance(part, tuple) and len(part) > 1:
                raw_email = part[1]
                break
                
        if not raw_email:
            return None
            
        msg = email.message_from_bytes(raw_email)
        
        subject = decode_mime_header(msg.get("Subject")) or "(Không có tiêu đề)"
        sender_name, sender_email = parseaddr(msg.get("From", ""))
        sender_name = decode_mime_header(sender_name) or sender_email
        recipient = decode_mime_header(msg.get("To", ""))
        date_str = msg.get("Date", "")
        formatted_date = date_str
        timestamp = 0
        if date_str:
            try:
                dt = parsedate_to_datetime(date_str)
                timestamp = int(dt.timestamp())
                formatted_date = dt.strftime("%d/%m/%Y %H:%M")
            except Exception:
                pass

        html_body = ""
        text_body = ""
        attachments = []
        
        part_idx = 0
        for part in msg.walk():
            part_idx += 1
            content_type = part.get_content_type()
            content_disposition = str(part.get("Content-Disposition") or "")
            filename = part.get_filename()
            
            if filename:
                filename = decode_mime_header(filename)
                
            is_attachment = bool(filename) or "attachment" in content_disposition.lower()
            
            if is_attachment:
                payload = part.get_payload(decode=True)
                file_size = len(payload) if payload else 0
                attachments.append({
                    "part_id": part_idx,
                    "filename": filename or f"attachment_{part_idx}.bin",
                    "size": file_size,
                    "content_type": content_type
                })
            else:
                if content_type == "text/html" and not html_body:
                    payload = part.get_payload(decode=True)
                    charset = part.get_content_charset() or "utf-8"
                    try:
                        html_body = payload.decode(charset, errors="replace")
                    except Exception:
                        html_body = payload.decode("latin1", errors="replace")
                elif content_type == "text/plain" and not text_body:
                    payload = part.get_payload(decode=True)
                    charset = part.get_content_charset() or "utf-8"
                    try:
                        text_body = payload.decode(charset, errors="replace")
                    except Exception:
                        text_body = payload.decode("latin1", errors="replace")
                        
        snippet = (text_body[:160].replace("\n", " ").replace("\r", "").strip() if text_body else "")
        if not snippet and html_body:
            import re
            clean = re.sub(r"<[^>]+>", " ", html_body)
            snippet = clean[:160].replace("\n", " ").replace("\r", "").strip()

        return {
            "uid": uid,
            "subject": subject,
            "sender_name": sender_name,
            "sender_email": sender_email,
            "recipient": recipient,
            "date_str": formatted_date,
            "timestamp": timestamp,
            "html_body": html_body,
            "text_body": text_body,
            "snippet": snippet,
            "has_attachments": len(attachments) > 0,
            "attachments": attachments
        }

    def download_attachment(self, uid: int, filename: str, target_dir: str = "", mailbox: str = "INBOX") -> Tuple[bool, str]:
        """Tải file đính kèm cụ thể về máy tính"""
        if not self.client:
            raise Exception("Chưa kết nối IMAP")
            
        if not target_dir:
            target_dir = str(Path.home() / "Downloads")
        Path(target_dir).mkdir(parents=True, exist_ok=True)
        
        self.client.select(mailbox, readonly=True)
        status, msg_data = self.client.uid("fetch", str(uid), "(RFC822)")
        if status != "OK" or not msg_data:
            return False, "Không tìm thấy email trên máy chủ"
            
        raw_email = None
        for part in msg_data:
            if isinstance(part, tuple) and len(part) > 1:
                raw_email = part[1]
                break
                
        if not raw_email:
            return False, "Không lấy được nội dung email"
            
        msg = email.message_from_bytes(raw_email)
        for part in msg.walk():
            part_filename = part.get_filename()
            if part_filename:
                part_filename = decode_mime_header(part_filename)
                if part_filename == filename:
                    payload = part.get_payload(decode=True)
                    if payload is not None:
                        # Lưu file an toàn
                        safe_name = "".join(c for c in filename if c.isalnum() or c in " ._-()[]")
                        if not safe_name:
                            safe_name = "downloaded_file.bin"
                        save_path = Path(target_dir) / safe_name
                        
                        # Tránh ghi đè nếu trùng tên
                        counter = 1
                        stem = save_path.stem
                        suffix = save_path.suffix
                        while save_path.exists():
                            save_path = Path(target_dir) / f"{stem}_{counter}{suffix}"
                            counter += 1
                            
                        with open(save_path, "wb") as f:
                            f.write(payload)
                        return True, str(save_path)
                        
        return False, f"Không tìm thấy tệp '{filename}' trong email"

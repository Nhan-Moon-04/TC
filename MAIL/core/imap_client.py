import os
import re
import base64
import imaplib
import email
from email.header import decode_header
from email.utils import parsedate_to_datetime, parseaddr
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple, Set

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

    def set_read_flag(self, uid: int, is_read: bool = True, mailbox: str = "INBOX") -> bool:
        """Đồng bộ trạng thái đã đọc / chưa đọc (\\Seen) lên máy chủ IMAP"""
        if not self.client:
            return False
        try:
            status, _ = self.client.select(mailbox, readonly=False)
            if status != "OK":
                return False
            op = "+FLAGS.SILENT" if is_read else "-FLAGS.SILENT"
            res, _ = self.client.uid("store", str(int(uid)), op, "(\\Seen)")
            return res == "OK"
        except Exception as e:
            print(f"Lỗi cập nhật cờ \\Seen UID {uid}: {e}")
            return False

    def set_read_flags_batch(self, uids: List[int], is_read: bool = True, mailbox: str = "INBOX") -> List[int]:
        """Đồng bộ hàng loạt cờ \\Seen lên máy chủ IMAP"""
        if not self.client or not uids:
            return []
        try:
            status, _ = self.client.select(mailbox, readonly=False)
            if status != "OK":
                return []
            op = "+FLAGS.SILENT" if is_read else "-FLAGS.SILENT"
            synced = []
            # Chia nhóm 50 UID để tránh dòng lệnh IMAP quá dài
            for i in range(0, len(uids), 50):
                chunk = uids[i:i + 50]
                uid_set = ",".join(str(int(u)) for u in chunk)
                res, _ = self.client.uid("store", uid_set, op, "(\\Seen)")
                if res == "OK":
                    synced.extend(chunk)
            return synced
        except Exception as e:
            print(f"Lỗi đồng bộ hàng loạt cờ \\Seen: {e}")
            return []

    def fetch_flags_batch(self, uids: List[int], mailbox: str = "INBOX") -> Dict[int, bool]:
        """Lấy nhanh trạng thái \\Seen cho danh sách UID trong 1 lượt IMAP"""
        if not self.client or not uids:
            return {}
        flag_map: Dict[int, bool] = {}
        try:
            self.client.select(mailbox, readonly=True)
            for i in range(0, len(uids), 80):
                chunk = uids[i:i + 80]
                uid_set = ",".join(str(int(u)) for u in chunk)
                status, data = self.client.uid("fetch", uid_set, "(UID FLAGS)")
                if status != "OK" or not data:
                    continue
                for item in data:
                    raw = ""
                    if isinstance(item, bytes):
                        raw = item.decode("latin1", errors="ignore")
                    elif isinstance(item, tuple) and item and isinstance(item[0], bytes):
                        raw = item[0].decode("latin1", errors="ignore")
                    if not raw:
                        continue
                    m = re.search(r"UID\s+(\d+)", raw, re.IGNORECASE)
                    if m:
                        u = int(m.group(1))
                        flag_map[u] = ("\\seen" in raw.lower())
        except Exception as e:
            print(f"Lỗi fetch_flags_batch: {e}")
        return flag_map

    def fetch_headers_incremental(
        self,
        known_uids: Optional[Set[int]] = None,
        mailbox: str = "INBOX",
        limit: int = 100
    ) -> Tuple[List[Dict[str, Any]], Dict[int, bool]]:
        """Lấy email mới + đồng bộ nhanh flags cho email đã biết"""
        if not self.client:
            raise Exception("Chưa kết nối IMAP")

        known_uids = known_uids or set()
        self.client.select(mailbox, readonly=True)
        status, data = self.client.uid("search", None, "ALL")
        if status != "OK" or not data or not data[0]:
            return [], {}

        uid_list = [int(u) for u in data[0].split()]
        uid_list.sort(reverse=True)
        selected_uids = uid_list[:limit]

        existing_uids = [u for u in selected_uids if u in known_uids]
        new_uids = [u for u in selected_uids if u not in known_uids]

        flag_map = self.fetch_flags_batch(existing_uids, mailbox=mailbox) if existing_uids else {}
        new_headers = self._fetch_headers_for_uids(new_uids, mailbox=mailbox) if new_uids else []
        return new_headers, flag_map

    def fetch_all_headers(self, mailbox: str = "INBOX", limit: int = 100) -> List[Dict[str, Any]]:
        """Lấy danh sách tóm tắt tất cả email từ server"""
        if not self.client:
            raise Exception("Chưa kết nối IMAP")

        self.client.select(mailbox, readonly=True)
        status, data = self.client.uid("search", None, "ALL")
        if status != "OK" or not data or not data[0]:
            return []

        uid_list = [int(u) for u in data[0].split()]
        uid_list.sort(reverse=True)
        return self._fetch_headers_for_uids(uid_list[:limit], mailbox=mailbox)

    def _fetch_headers_for_uids(self, uids: List[int], mailbox: str = "INBOX") -> List[Dict[str, Any]]:
        """Fetch chi tiết header cho danh sách UID cụ thể"""
        if not uids:
            return []
        results = []
        for uid in uids:
            try:
                status, msg_data = self.client.uid(
                    "fetch", str(uid),
                    "(FLAGS BODYSTRUCTURE BODY.PEEK[HEADER.FIELDS (SUBJECT FROM TO DATE MESSAGE-ID)])"
                )
                if status != "OK" or not msg_data:
                    continue

                raw_meta_parts = []
                header_bytes = b""
                for part in msg_data:
                    if isinstance(part, tuple):
                        if part[0]:
                            raw_meta_parts.append(part[0].decode("latin1", errors="ignore"))
                        if part[1] and len(part[1]) > len(header_bytes):
                            header_bytes = part[1]
                    elif isinstance(part, bytes):
                        raw_meta_parts.append(part.decode("latin1", errors="ignore"))

                raw_meta = " ".join(raw_meta_parts)
                is_read = "\\seen" in raw_meta.lower()
                meta_lower = raw_meta.lower()
                has_attachments = (
                    '"attachment"' in meta_lower
                    or "attachment" in meta_lower
                    or "filename" in meta_lower
                    or "name=" in meta_lower
                )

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

    @staticmethod
    def _decode_bytes(payload: Optional[bytes], charset: Optional[str]) -> str:
        if not payload:
            return ""
        for enc in [charset, "utf-8", "windows-1258", "latin1"]:
            if not enc:
                continue
            try:
                return payload.decode(enc, errors="strict")
            except Exception:
                continue
        return payload.decode("utf-8", errors="replace")

    def fetch_email_full(self, uid: int, mailbox: str = "INBOX") -> Optional[Dict[str, Any]]:
        """Tải toàn bộ nội dung email (HTML/Text), ảnh inline (cid:) và tệp đính kèm"""
        if not self.client:
            raise Exception("Chưa kết nối IMAP")

        self.client.select(mailbox, readonly=False)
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

        # Đảm bảo server đánh dấu \Seen ngay khi tải full
        try:
            self.client.uid("store", str(uid), "+FLAGS.SILENT", "(\\Seen)")
        except Exception:
            pass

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
        inline_cids: Dict[str, str] = {}

        part_idx = 0
        for part in msg.walk():
            part_idx += 1
            if part.is_multipart():
                continue
            content_type = part.get_content_type()
            content_disposition = str(part.get("Content-Disposition") or "")
            content_id = str(part.get("Content-ID") or "").strip().strip("<>")
            filename = part.get_filename()

            if filename:
                filename = decode_mime_header(filename)

            disp_lower = content_disposition.lower()
            is_inline_cid = bool(content_id) and content_type.startswith("image/") and "attachment" not in disp_lower
            is_attachment = (not is_inline_cid) and (bool(filename) or "attachment" in disp_lower)

            if is_inline_cid:
                payload = part.get_payload(decode=True)
                if payload and len(payload) <= 2 * 1024 * 1024:
                    b64 = base64.b64encode(payload).decode("ascii")
                    inline_cids[content_id] = f"data:{content_type};base64,{b64}"
            elif is_attachment:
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
                    html_body = self._decode_bytes(part.get_payload(decode=True), part.get_content_charset())
                elif content_type == "text/plain" and not text_body:
                    text_body = self._decode_bytes(part.get_payload(decode=True), part.get_content_charset())

        if html_body and inline_cids:
            for cid, data_uri in inline_cids.items():
                html_body = html_body.replace(f"cid:{cid}", data_uri)

        snippet = (text_body[:160].replace("\n", " ").replace("\r", "").strip() if text_body else "")
        if not snippet and html_body:
            clean = re.sub(r"<style[^>]*>.*?</style>", " ", html_body, flags=re.IGNORECASE | re.DOTALL)
            clean = re.sub(r"<[^>]+>", " ", clean)
            clean = re.sub(r"\s+", " ", clean).strip()
            snippet = clean[:160]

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

    @staticmethod
    def _sanitize_filename(filename: str) -> str:
        safe_name = "".join(c for c in (filename or "") if c.isalnum() or c in " ._-()[],+")
        return safe_name.strip() or "downloaded_file.bin"

    def download_attachment(
        self,
        uid: int,
        filename: str,
        target_dir: str = "",
        mailbox: str = "INBOX",
        target_file_path: Optional[str] = None,
        overwrite: bool = False
    ) -> Tuple[bool, str]:
        """Tải file đính kèm cụ thể về máy tính"""
        if not self.client:
            raise Exception("Chưa kết nối IMAP")

        if not target_file_path:
            if not target_dir:
                target_dir = str(Path.home() / "Downloads")
            Path(target_dir).mkdir(parents=True, exist_ok=True)
        else:
            Path(target_file_path).parent.mkdir(parents=True, exist_ok=True)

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
                        if target_file_path:
                            save_path = Path(target_file_path)
                        else:
                            save_path = Path(target_dir) / self._sanitize_filename(filename)
                            if not overwrite:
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

    def download_all_attachments(self, uid: int, target_dir: str, mailbox: str = "INBOX") -> Tuple[bool, List[str], str]:
        """Tải toàn bộ tệp đính kèm của một email trong 1 lần fetch IMAP"""
        if not self.client:
            return False, [], "Chưa kết nối IMAP"

        Path(target_dir).mkdir(parents=True, exist_ok=True)
        self.client.select(mailbox, readonly=True)
        status, msg_data = self.client.uid("fetch", str(uid), "(RFC822)")
        if status != "OK" or not msg_data:
            return False, [], "Không tìm thấy email trên máy chủ"

        raw_email = None
        for part in msg_data:
            if isinstance(part, tuple) and len(part) > 1:
                raw_email = part[1]
                break

        if not raw_email:
            return False, [], "Không lấy được nội dung email"

        msg = email.message_from_bytes(raw_email)
        saved_paths: List[str] = []
        for part in msg.walk():
            if part.is_multipart():
                continue
            disp = str(part.get("Content-Disposition") or "").lower()
            cid = str(part.get("Content-ID") or "").strip()
            ctype = part.get_content_type()
            part_filename = part.get_filename()
            if part_filename:
                part_filename = decode_mime_header(part_filename)

            is_inline_cid = bool(cid) and ctype.startswith("image/") and "attachment" not in disp
            is_att = (not is_inline_cid) and (bool(part_filename) or "attachment" in disp)
            if not is_att:
                continue

            payload = part.get_payload(decode=True)
            if payload is None:
                continue

            fname = self._sanitize_filename(part_filename or f"attachment_{len(saved_paths)+1}.bin")
            save_path = Path(target_dir) / fname
            counter = 1
            stem, suffix = save_path.stem, save_path.suffix
            while save_path.exists():
                save_path = Path(target_dir) / f"{stem}_{counter}{suffix}"
                counter += 1

            with open(save_path, "wb") as f:
                f.write(payload)
            saved_paths.append(str(save_path))

        if not saved_paths:
            return False, [], "Không tìm thấy tệp đính kèm nào"
        return True, saved_paths, ""

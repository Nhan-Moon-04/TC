import os
import sys
import json
import socket
from pathlib import Path
from typing import Dict, Any, List

import webview

# Thêm thư mục hiện tại hoặc sys._MEIPASS vào sys.path để import modules và load assets
if getattr(sys, 'frozen', False):
    CURRENT_DIR = Path(sys._MEIPASS)
else:
    CURRENT_DIR = Path(__file__).resolve().parent

if str(CURRENT_DIR) not in sys.path:
    sys.path.insert(0, str(CURRENT_DIR))

from core.database import (
    init_db, save_account, get_account, clear_account,
    get_emails_list, get_email_full, get_stats, mark_email_read,
    upsert_email_detail
)
from core.imap_client import HiepLoiImapClient
from core.notifier_server import NotifierService, get_local_ip
from core.tray_icon import HiepLoiTray

class AppApi:
    def __init__(self, notifier_service: NotifierService):
        self.notifier = notifier_service
        self._window = None
        self._tray = None

    def set_window(self, window, tray=None):
        self._window = window
        self._tray = tray

    def minimize_to_tray(self):
        if self._window:
            self._window.hide()
            if self._tray and self._tray.icon:
                self._tray.icon.notify("Aerion đang chạy ngầm trong khay hệ thống.", "Aerion Mail Sync")
        return {"success": True}

    def get_saved_account(self) -> Any:
        return get_account()

    def login(self, host: str, port: int, username: str, password: str, security: str = "None", remember: bool = True) -> Dict[str, Any]:
        """Xác thực tài khoản qua IMAP và lưu thông tin nếu thành công"""
        client = HiepLoiImapClient(
            host=host,
            port=int(port),
            username=username,
            password=password,
            security=security
        )
        success, message = client.connect()
        if not success:
            return {"success": False, "message": message}
            
        client.disconnect()
        
        if remember:
            save_account(host, int(port), username, password, security, auto_login=True)
            
        # Kích hoạt đồng bộ lần đầu ngay sau khi login
        self.notifier.check_new_emails_now()
        return {"success": True, "message": "Đăng nhập thành công"}

    def logout(self) -> Dict[str, Any]:
        clear_account()
        return {"success": True}

    def get_emails(self, filter_type: str = "all", search: str = "") -> List[Dict[str, Any]]:
        return get_emails_list(filter_type=filter_type, search=search, limit=100)

    def get_email_detail(self, uid: int) -> Any:
        # Kiểm tra xem đã có trong cache chưa
        cached = get_email_full(int(uid))
        if cached and (cached.get("html_body") or cached.get("text_body")):
            mark_email_read(int(uid), True)
            return cached

        # Nếu chưa tải full body, kết nối IMAP để tải về
        account = get_account()
        if not account:
            return cached

        client = HiepLoiImapClient(
            host=account["host"],
            port=account["port"],
            username=account["username"],
            password=account["password"],
            security=account["security"]
        )
        success, _ = client.connect()
        if not success:
            return cached

        try:
            full_mail = client.fetch_email_full(int(uid))
            client.disconnect()
            if full_mail:
                upsert_email_detail(
                    int(uid),
                    full_mail.get("html_body", ""),
                    full_mail.get("text_body", ""),
                    full_mail.get("attachments", [])
                )
                mark_email_read(int(uid), True)
                return full_mail
        except Exception as e:
            print(f"Lỗi tải chi tiết mail UID {uid}: {e}")

        return cached

    def download_attachment(self, uid: int, filename: str) -> Dict[str, Any]:
        account = get_account()
        if not account:
            return {"success": False, "message": "Chưa có tài khoản cấu hình"}

        # Thư mục Downloads mặc định
        downloads_dir = str(Path.home() / "Downloads" / "HiepLoiMail")
        Path(downloads_dir).mkdir(parents=True, exist_ok=True)

        client = HiepLoiImapClient(
            host=account["host"],
            port=account["port"],
            username=account["username"],
            password=account["password"],
            security=account["security"]
        )
        success, msg = client.connect()
        if not success:
            return {"success": False, "message": msg}

        ok, file_path = client.download_attachment(int(uid), filename, target_dir=downloads_dir)
        client.disconnect()

        if ok:
            return {"success": True, "path": file_path}
        return {"success": False, "message": file_path}

    def sync_now(self) -> Dict[str, Any]:
        return self.notifier.check_new_emails_now()

    def get_stats(self) -> Dict[str, int]:
        return get_stats()

    def get_network_info(self) -> Dict[str, Any]:
        return {
            "local_ip": get_local_ip(),
            "port": self.notifier.port,
            "connected_devices": len(self.notifier.active_websockets),
            "pc_name": socket.gethostname()
        }

    def test_notify_android(self) -> Dict[str, Any]:
        sample_mail = {
            "uid": 999999,
            "subject": "🔔 [TEST] Thông báo nhận mail mới",
            "sender_name": "Hệ thống HiepLoi Sync",
            "sender_email": "notification@hieploivn.com",
            "date_str": "Bây giờ",
            "has_attachments": False,
            "snippet": "Kiểm tra kết nối và nhận thông báo thành công!"
        }
        self.notifier.broadcast_sync("NEW_MAIL", {"mail": sample_mail, "is_test": True})
        return {"success": True, "notified_clients": len(self.notifier.active_websockets)}

def main():
    # 1. Khởi tạo Database
    init_db()

    # 2. Khởi chạy Notifier Server (WebSocket + UDP Beacon + Background Checker)
    notifier = NotifierService(port=8765, udp_port=45454)
    notifier.start()

    # 3. Tạo API kết nối GUI
    api = AppApi(notifier)

    # Callback khi có mail mới ngầm -> gửi vào GUI
    def on_new_mail(mails):
        if api._window:
            try:
                js_code = f"if(window.onNewMailsReceived) {{ window.onNewMailsReceived({json.dumps(mails, ensure_ascii=False)}); }}"
                api._window.evaluate_js(js_code)
            except Exception as e:
                print(f"Lỗi evaluate_js: {e}")

    notifier.on_new_mail_callback = on_new_mail

    # 4. Tạo cửa sổ WebView
    gui_dir = CURRENT_DIR / "gui"
    index_html = gui_dir / "index.html"

    window = webview.create_window(
        title="Aerion - HiepLoi Mail Notifier",
        url=str(index_html),
        js_api=api,
        width=1240,
        height=800,
        min_size=(960, 640),
        background_color="#ffffff",
        easy_drag=False
    )
    
    # 5. Khởi tạo System Tray Icon
    tray = HiepLoiTray(window, notifier)
    tray.start()
    api.set_window(window, tray)

    def on_closing():
        # Khi người dùng nhấn nút X đỏ, ẩn cửa sổ về khay hệ thống thay vì thoát
        window.hide()
        if tray.icon:
            tray.icon.notify("Aerion đang chạy ngầm trong khay hệ thống.", "Aerion Mail Sync")
        return False

    window.events.closing += on_closing

    try:
        webview.start(debug=False)
    finally:
        if tray.icon:
            tray.icon.stop()
        notifier.stop()

if __name__ == "__main__":
    main()

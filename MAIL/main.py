import os
import sys
import json
import socket
import zipfile
import subprocess
import importlib
import webbrowser
from pathlib import Path
from typing import Dict, Any, List, Optional

# Tối ưu hóa bộ nhớ cho WebView2 (Chromium) - giảm RAM tối đa khi chạy
os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = (
    "--disable-features=Translate,OptimizationHints,MediaRouter "
    "--renderer-process-limit=1 "
    "--js-flags=--max-old-space-size=48 "
    "--disk-cache-size=10485760 "
    "--media-cache-size=1048576 "
    "--disable-gpu-shader-disk-cache "
    "--enable-features=IntensiveWakeUpThrottling "
    "--disable-background-networking"
)

import webview
import ctypes
import threading
import time
from ctypes import wintypes

_single_instance_mutex = None


# ── Windows Taskbar Flash Helpers ────────────────────────────────────────────

class FLASHWINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("hwnd", wintypes.HWND),
        ("dwFlags", wintypes.DWORD),
        ("uCount", wintypes.UINT),
        ("dwTimeout", wintypes.DWORD),
    ]


FLASHW_STOP = 0x00000000
FLASHW_CAPTION = 0x00000001
FLASHW_TRAY = 0x00000002
FLASHW_ALL = 0x00000003
FLASHW_TIMER = 0x00000004
SW_SHOWMINNOACTIVE = 7


def _invoke_on_ui(window, fn):
    """Thực thi callback an toàn trên UI thread của WinForms"""
    if not window or not getattr(window, "native", None):
        return
    form = window.native
    try:
        if getattr(form, "InvokeRequired", False):
            dotnet_sys = importlib.import_module("System")
            form.Invoke(dotnet_sys.Action(fn))
        else:
            fn()
    except Exception as e:
        print(f"UI invoke error: {e}")


def flash_window_taskbar(window, active: bool = True, reveal_if_hidden: bool = False):
    """Chớp icon trên Taskbar Windows liên tục cho tới khi người dùng vào xem mail"""
    if sys.platform != "win32" or not window or not getattr(window, "native", None):
        return

    def _do_flash():
        form = window.native
        if not form or getattr(form, "IsDisposed", False):
            return
        try:
            hwnd = int(form.Handle.ToInt32())
        except Exception:
            return

        if active and reveal_if_hidden and not form.Visible:
            try:
                winforms = importlib.import_module("System.Windows.Forms")
                form.ShowInTaskbar = True
                form.WindowState = winforms.FormWindowState.Minimized
                ctypes.windll.user32.ShowWindow(hwnd, SW_SHOWMINNOACTIVE)
            except Exception as e:
                print(f"Lỗi hiện minimized trên taskbar: {e}")

        flags = (FLASHW_ALL | FLASHW_TIMER) if active else FLASHW_STOP
        fw = FLASHWINFO(
            cbSize=ctypes.sizeof(FLASHWINFO),
            hwnd=hwnd,
            dwFlags=flags,
            uCount=0,
            dwTimeout=0,
        )
        ctypes.windll.user32.FlashWindowEx(ctypes.byref(fw))

    _invoke_on_ui(window, _do_flash)

def check_single_instance():
    """Đảm bảo chỉ có duy nhất 1 phiên bản HiepLoiMail được chạy"""
    if sys.platform != "win32":
        return
    global _single_instance_mutex
    ERROR_ALREADY_EXISTS = 183
    mutex_name = "Global\\HiepLoiMail_SingleInstance_Mutex"
    _single_instance_mutex = ctypes.windll.kernel32.CreateMutexW(None, False, mutex_name)
    last_error = ctypes.windll.kernel32.GetLastError()
    if last_error == ERROR_ALREADY_EXISTS:
        ctypes.windll.user32.MessageBoxW(
            0,
            "HiepLoi Mail đang chạy ngầm trong khay hệ thống (góc phải bên dưới màn hình)!\n\nVui lòng bấm chuột vào biểu tượng phong bì màu cam ở khay hệ thống để mở lại.",
            "HiepLoi Mail - Đang Chạy Ngầm",
            0x40 | 0x10000
        )
        sys.exit(0)

def trim_process_memory():
    """Giải phóng toàn bộ working set RAM của tiến trình cha và con (msedgewebview2)"""
    if sys.platform != "win32":
        return
    try:
        # 1. Thu hồi RAM tiến trình Python hiện tại
        ctypes.windll.psapi.EmptyWorkingSet(ctypes.windll.kernel32.GetCurrentProcess())

        # 2. Thu hồi RAM các tiến trình con và cháu của WebView2
        current_pid = os.getpid()
        TH32CS_SNAPPROCESS = 0x00000002
        h_snapshot = ctypes.windll.kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if not h_snapshot:
            return

        class PROCESSENTRY32(ctypes.Structure):
            _fields_ = [
                ("dwSize", wintypes.DWORD),
                ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_void_p),
                ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", wintypes.DWORD),
                ("szExeFile", ctypes.c_char * 260)
            ]

        pe = PROCESSENTRY32()
        pe.dwSize = ctypes.sizeof(PROCESSENTRY32)

        all_procs = {}
        if ctypes.windll.kernel32.Process32First(h_snapshot, ctypes.byref(pe)):
            while True:
                all_procs[pe.th32ProcessID] = pe.th32ParentProcessID
                if not ctypes.windll.kernel32.Process32Next(h_snapshot, ctypes.byref(pe)):
                    break
        ctypes.windll.kernel32.CloseHandle(h_snapshot)

        def get_all_descendants(p_id):
            descendants = []
            for pid, parent in all_procs.items():
                if parent == p_id:
                    descendants.append(pid)
                    descendants.extend(get_all_descendants(pid))
            return descendants

        child_pids = get_all_descendants(current_pid)

        # PROCESS_SET_QUOTA = 0x0100, PROCESS_QUERY_INFORMATION = 0x0400
        for c_pid in child_pids:
            h_proc = ctypes.windll.kernel32.OpenProcess(0x0100 | 0x0400, False, c_pid)
            if h_proc:
                try:
                    ctypes.windll.psapi.EmptyWorkingSet(h_proc)
                except Exception:
                    pass
                finally:
                    ctypes.windll.kernel32.CloseHandle(h_proc)
    except Exception:
        pass

def start_memory_trim_daemon(is_hidden_func):
    def daemon_worker():
        while True:
            time.sleep(60)
            if is_hidden_func():
                trim_process_memory()
    t = threading.Thread(target=daemon_worker, daemon=True, name="MemoryTrimDaemon")
    t.start()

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
    mark_emails_read_batch, toggle_email_star,
    upsert_email_detail, save_draft, get_drafts, delete_draft, delete_email,
    get_setting, set_setting, get_all_settings, update_check_interval,
    DEFAULT_DB_DIR
)
from core.imap_client import HiepLoiImapClient
from core.smtp_client import HiepLoiSmtpClient, get_account_presets
from core.notifier_server import NotifierService, get_local_ip
from core.tray_icon import HiepLoiTray, save_aerion_ico

DANGEROUS_EXTENSIONS = {
    ".exe", ".bat", ".cmd", ".ps1", ".vbs", ".vbe", ".js", ".jse",
    ".wsf", ".wsh", ".scr", ".msi", ".msp", ".com", ".pif", ".hta",
    ".lnk", ".reg", ".dll", ".sys", ".cpl", ".jar"
}


def _find_defender_cli() -> Optional[Path]:
    platform_dir = Path("C:/ProgramData/Microsoft/Windows Defender/Platform")
    if platform_dir.exists():
        candidates = sorted(platform_dir.glob("*/MpCmdRun.exe"), reverse=True)
        for c in candidates:
            if c.is_file():
                return c
    fallback = Path("C:/Program Files/Windows Defender/MpCmdRun.exe")
    return fallback if fallback.is_file() else None


def scan_attachment_security(file_path: Path) -> Dict[str, Any]:
    """Kiểm tra phần mở rộng, nội dung file nén và quét virus qua Windows Defender"""
    ext = file_path.suffix.lower()
    if ext in DANGEROUS_EXTENSIONS:
        return {
            "status": "warning",
            "reason": f"Tệp có đuôi '{ext}' là dạng thực thi/script có thể gây hại cho máy tính."
        }

    # Kiểm tra file bên trong .zip nếu là file nén
    if ext == ".zip":
        try:
            with zipfile.ZipFile(file_path, "r") as zf:
                risky_inside = [
                    name for name in zf.namelist()
                    if Path(name).suffix.lower() in DANGEROUS_EXTENSIONS
                ]
                if risky_inside:
                    sample = ", ".join(risky_inside[:3])
                    return {
                        "status": "warning",
                        "reason": f"Tệp nén ZIP chứa tệp thực thi nguy hiểm: {sample}"
                    }
        except Exception:
            pass

    # Quét bằng Windows Defender (MpCmdRun.exe) nếu có trên máy
    defender = _find_defender_cli()
    scan_engine = "Extension & Archive Guard"
    if defender and sys.platform == "win32":
        try:
            CREATE_NO_WINDOW = 0x08000000
            proc = subprocess.run(
                [str(defender), "-Scan", "-ScanType", "3", "-DisableRemediation", "-File", str(file_path)],
                capture_output=True,
                text=True,
                timeout=18,
                creationflags=CREATE_NO_WINDOW
            )
            scan_engine = "Windows Defender"
            if proc.returncode == 2:
                try:
                    file_path.unlink(missing_ok=True)
                except Exception:
                    pass
                return {
                    "status": "infected",
                    "scan_engine": scan_engine,
                    "reason": "Windows Defender phát hiện mã độc/virus trong tệp đính kèm! Tệp tạm đã bị chặn và xóa."
                }
        except Exception as e:
            print(f"Defender scan skipped: {e}")

    return {"status": "clean", "scan_engine": scan_engine}


class AppApi:
    def __init__(self, notifier_service: NotifierService):
        self.notifier = notifier_service
        self._window = None
        self._tray = None
        self._on_hide_callback = None
        self._on_show_callback = None
        self._alert_active = False

    def set_window(self, window, tray=None, on_hide_callback=None, on_show_callback=None):
        self._window = window
        self._tray = tray
        self._on_hide_callback = on_hide_callback
        self._on_show_callback = on_show_callback

    # ── Window Controls (thay thế thanh tiêu đề Windows) ──────────────────────

    def window_minimize(self) -> Dict[str, Any]:
        if self._window:
            self._window.minimize()
        return {"success": True}

    def window_toggle_maximize(self) -> Dict[str, Any]:
        if not self._window:
            return {"success": False, "maximized": False}
        result = {"maximized": False}

        def _toggle():
            form = getattr(self._window, "native", None)
            if not form:
                return
            winforms = importlib.import_module("System.Windows.Forms")
            if form.WindowState == winforms.FormWindowState.Maximized:
                form.WindowState = winforms.FormWindowState.Normal
                result["maximized"] = False
            else:
                try:
                    screen = winforms.Screen.FromHandle(form.Handle)
                    form.MaximizedBounds = screen.WorkingArea
                except Exception:
                    pass
                form.WindowState = winforms.FormWindowState.Maximized
                result["maximized"] = True

        _invoke_on_ui(self._window, _toggle)
        return {"success": True, **result}

    def start_window_resize(self, direction: str) -> Dict[str, Any]:
        """Kéo giãn kích thước cửa sổ không viền theo 8 hướng (n, s, e, w, ne, nw, se, sw)"""
        if sys.platform != "win32" or not self._window or not getattr(self._window, "native", None):
            return {"success": False}
        valid_dirs = {"n", "s", "e", "w", "ne", "nw", "se", "sw"}
        if direction not in valid_dirs:
            return {"success": False}

        form = self._window.native
        winforms = importlib.import_module("System.Windows.Forms")
        if form.WindowState == winforms.FormWindowState.Maximized:
            return {"success": False}

        class POINT(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

        pt0 = POINT()
        ctypes.windll.user32.GetCursorPos(ctypes.byref(pt0))
        start_bounds = {"x": 0, "y": 0, "w": 0, "h": 0, "min_w": 900, "min_h": 600}

        def _read_bounds():
            start_bounds["x"] = int(form.Left)
            start_bounds["y"] = int(form.Top)
            start_bounds["w"] = int(form.Width)
            start_bounds["h"] = int(form.Height)
            start_bounds["min_w"] = max(760, int(form.MinimumSize.Width))
            start_bounds["min_h"] = max(520, int(form.MinimumSize.Height))

        _invoke_on_ui(self._window, _read_bounds)

        def _resize_loop():
            last_rect = None
            pt = POINT()
            while ctypes.windll.user32.GetAsyncKeyState(0x01) & 0x8000:
                ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
                dx = pt.x - pt0.x
                dy = pt.y - pt0.y

                nx, ny = start_bounds["x"], start_bounds["y"]
                nw, nh = start_bounds["w"], start_bounds["h"]
                min_w, min_h = start_bounds["min_w"], start_bounds["min_h"]

                if "e" in direction:
                    nw = max(min_w, start_bounds["w"] + dx)
                if "s" in direction:
                    nh = max(min_h, start_bounds["h"] + dy)
                if "w" in direction:
                    candidate_w = start_bounds["w"] - dx
                    if candidate_w >= min_w:
                        nw = candidate_w
                        nx = start_bounds["x"] + dx
                    else:
                        nw = min_w
                        nx = start_bounds["x"] + (start_bounds["w"] - min_w)
                if "n" in direction:
                    candidate_h = start_bounds["h"] - dy
                    if candidate_h >= min_h:
                        nh = candidate_h
                        ny = start_bounds["y"] + dy
                    else:
                        nh = min_h
                        ny = start_bounds["y"] + (start_bounds["h"] - min_h)

                rect = (nx, ny, nw, nh)
                if rect != last_rect:
                    last_rect = rect
                    _invoke_on_ui(self._window, lambda r=rect: form.SetBounds(r[0], r[1], r[2], r[3]))
                time.sleep(0.01)

        threading.Thread(target=_resize_loop, daemon=True, name="FramelessResizeThread").start()
        return {"success": True}

    def minimize_to_tray(self) -> Dict[str, Any]:
        if self._window:
            self._window.hide()
            if self._on_hide_callback:
                try:
                    self._on_hide_callback()
                except Exception:
                    pass
            if self._tray and self._tray.icon:
                self._tray.icon.notify("Aerion đang chạy ngầm trong khay hệ thống.", "Aerion Mail Sync")
        return {"success": True}

    def quit_app(self) -> Dict[str, Any]:
        if self._tray:
            self._tray.on_exit()
        else:
            self.notifier.stop()
            os._exit(0)
        return {"success": True}

    def _stop_new_mail_alert(self):
        """Dừng chớp icon taskbar & khay hệ thống khi người dùng đã vào xem mail"""
        self._alert_active = False
        if self._window:
            flash_window_taskbar(self._window, active=False)
        if self._tray:
            stats = get_stats()
            self._tray.set_new_mail_alert(False, stats.get("unread", 0))

    def trigger_new_mail_alert(self):
        """Bật chớp icon taskbar & khay hệ thống khi có mail mới"""
        self._alert_active = True
        stats = get_stats()
        unread = stats.get("unread", 0)
        if get_setting("flash_taskbar", "1") == "1":
            if self._window:
                flash_window_taskbar(self._window, active=True, reveal_if_hidden=True)
            if self._tray:
                self._tray.set_new_mail_alert(True, unread)

    def acknowledge_new_mail_alert(self) -> Dict[str, Any]:
        self._stop_new_mail_alert()
        return {"success": True}

    # ── Settings & Theme ──────────────────────────────────────────────────────

    def get_app_settings(self) -> Dict[str, Any]:
        raw = get_all_settings()
        acc = get_account()
        return {
            "theme": raw.get("theme", "dark"),
            "sound_enabled": raw.get("sound_enabled", "1") == "1",
            "flash_taskbar": raw.get("flash_taskbar", "1") == "1",
            "check_interval": acc.get("check_interval", 20) if acc else int(raw.get("check_interval", "20")),
        }

    def save_app_settings(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        if "theme" in payload:
            theme = "light" if payload["theme"] == "light" else "dark"
            set_setting("theme", theme)
            if self._window and getattr(self._window, "native", None):
                def _apply_bg():
                    drawing = importlib.import_module("System.Drawing")
                    self._window.native.BackColor = drawing.ColorTranslator.FromHtml("#f8fafc" if theme == "light" else "#0f172a")
                _invoke_on_ui(self._window, _apply_bg)
        if "sound_enabled" in payload:
            set_setting("sound_enabled", "1" if payload["sound_enabled"] else "0")
        if "flash_taskbar" in payload:
            enabled = bool(payload["flash_taskbar"])
            set_setting("flash_taskbar", "1" if enabled else "0")
            if not enabled:
                self._stop_new_mail_alert()
        if "check_interval" in payload:
            sec = max(10, min(600, int(payload["check_interval"])))
            set_setting("check_interval", str(sec))
            update_check_interval(sec)
        return {"success": True, **self.get_app_settings()}

    def open_external_url(self, url: str) -> Dict[str, Any]:
        u = (url or "").strip()
        if u.startswith(("http://", "https://", "mailto:")):
            webbrowser.open(u)
            return {"success": True}
        return {"success": False}

    # ── Account ───────────────────────────────────────────────────────────────

    def get_saved_account(self) -> Any:
        return get_account()

    def get_account_presets(self) -> Dict[str, Any]:
        """Trả về preset server settings cho từng loại tài khoản"""
        return get_account_presets()

    def login(self, host: str, port: int, username: str, password: str,
              security: str = "None", remember: bool = True,
              account_type: str = "custom",
              smtp_host: str = "", smtp_port: int = 587,
              smtp_security: str = "STARTTLS") -> Dict[str, Any]:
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
            save_account(
                host=host, port=int(port), username=username, password=password,
                security=security, auto_login=True,
                account_type=account_type,
                smtp_host=smtp_host, smtp_port=int(smtp_port), smtp_security=smtp_security
            )

        # Kích hoạt đồng bộ lần đầu ngay sau khi login
        threading.Thread(target=self.notifier.check_new_emails_now, daemon=True).start()
        return {"success": True, "message": "Đăng nhập thành công"}

    def logout(self) -> Dict[str, Any]:
        self._stop_new_mail_alert()
        clear_account()
        return {"success": True}

    # ── Email List / Detail ───────────────────────────────────────────────────

    def get_emails(self, filter_type: str = "all", search: str = "") -> List[Dict[str, Any]]:
        return get_emails_list(filter_type=filter_type, search=search, limit=100)

    def get_email_detail(self, uid: int) -> Any:
        uid = int(uid)
        # Người dùng đã bấm vào xem mail -> dừng chớp icon taskbar ngay
        self._stop_new_mail_alert()

        # Kiểm tra xem đã có trong cache chưa
        cached = get_email_full(uid)
        if cached and (cached.get("html_body") or cached.get("text_body")):
            if not cached.get("is_read"):
                mark_email_read(uid, True, dirty=True)
                self.notifier.sync_read_flags_async([uid], True)
                cached["is_read"] = 1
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
            full_mail = client.fetch_email_full(uid)
            client.disconnect()
            if full_mail:
                upsert_email_detail(
                    uid,
                    full_mail.get("html_body", ""),
                    full_mail.get("text_body", ""),
                    full_mail.get("attachments", []),
                    snippet=full_mail.get("snippet", "")
                )
                mark_email_read(uid, True, dirty=False)
                full_mail["is_read"] = 1
                full_mail["is_starred"] = cached.get("is_starred", 0) if cached else 0
                return full_mail
        except Exception as e:
            print(f"Lỗi tải chi tiết mail UID {uid}: {e}")

        return cached

    def _ensure_cached_attachment(self, uid: int, filename: str) -> Optional[Path]:
        """Tải tệp đính kèm vào thư mục cache cục bộ nếu chưa có"""
        cache_dir = DEFAULT_DB_DIR / "AttachmentCache" / str(int(uid))
        cache_dir.mkdir(parents=True, exist_ok=True)
        safe_name = HiepLoiImapClient._sanitize_filename(filename)
        cached_path = cache_dir / safe_name
        if cached_path.exists() and cached_path.stat().st_size > 0:
            return cached_path

        account = get_account()
        if not account:
            return None
        client = HiepLoiImapClient(
            host=account["host"],
            port=account["port"],
            username=account["username"],
            password=account["password"],
            security=account["security"]
        )
        ok, _ = client.connect()
        if not ok:
            return None
        try:
            dl_ok, out_path = client.download_attachment(
                int(uid), filename, target_file_path=str(cached_path), overwrite=True
            )
            return Path(out_path) if dl_ok else None
        finally:
            client.disconnect()

    def open_attachment(self, uid: int, filename: str, force_unsafe: bool = False) -> Dict[str, Any]:
        """Quét virus + kiểm tra đuôi tệp trước khi mở bằng ứng dụng mặc định (Excel, Word, PDF...)"""
        cached_path = self._ensure_cached_attachment(int(uid), filename)
        if not cached_path or not cached_path.exists():
            return {"success": False, "status": "error", "message": "Không thể tải tệp đính kèm từ máy chủ."}

        scan = scan_attachment_security(cached_path)
        if scan["status"] == "infected":
            return {"success": False, **scan}

        if scan["status"] == "warning" and not force_unsafe:
            return {"success": False, **scan, "filename": cached_path.name}

        try:
            if sys.platform == "win32":
                os.startfile(str(cached_path))
            else:
                webbrowser.open(cached_path.as_uri())
            return {
                "success": True,
                "status": "clean",
                "scan_engine": scan.get("scan_engine", "Security Guard"),
                "path": str(cached_path)
            }
        except Exception as e:
            return {"success": False, "status": "error", "message": f"Không thể mở tệp: {str(e)}"}

    def save_attachment_as(self, uid: int, filename: str) -> Dict[str, Any]:
        """Lưu tệp đính kèm tới vị trí người dùng chọn (như Save As của Outlook)"""
        if not self._window:
            return {"success": False, "message": "Cửa sổ chưa sẵn sàng"}
        account = get_account()
        if not account:
            return {"success": False, "message": "Chưa có tài khoản cấu hình"}

        safe_name = HiepLoiImapClient._sanitize_filename(filename)
        default_dir = str(Path.home() / "Downloads")
        chosen = self._window.create_file_dialog(
            webview.FileDialog.SAVE,
            directory=default_dir,
            save_filename=safe_name
        )
        if not chosen:
            return {"success": False, "cancelled": True}
        target_path = chosen[0] if isinstance(chosen, (list, tuple)) else str(chosen)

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
        try:
            ok, out_path = client.download_attachment(
                int(uid), filename, target_file_path=target_path, overwrite=True
            )
            if ok:
                return {"success": True, "path": out_path}
            return {"success": False, "message": out_path}
        finally:
            client.disconnect()

    def save_all_attachments(self, uid: int) -> Dict[str, Any]:
        """Chọn thư mục và lưu toàn bộ tệp đính kèm của email (Save All như Outlook)"""
        if not self._window:
            return {"success": False, "message": "Cửa sổ chưa sẵn sàng"}
        account = get_account()
        if not account:
            return {"success": False, "message": "Chưa có tài khoản cấu hình"}

        default_dir = str(Path.home() / "Downloads")
        chosen = self._window.create_file_dialog(
            webview.FileDialog.FOLDER,
            directory=default_dir
        )
        if not chosen:
            return {"success": False, "cancelled": True}
        folder = chosen[0] if isinstance(chosen, (list, tuple)) else str(chosen)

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
        try:
            ok, paths, err = client.download_all_attachments(int(uid), target_dir=folder)
            if ok:
                return {"success": True, "count": len(paths), "folder": folder, "paths": paths}
            return {"success": False, "message": err}
        finally:
            client.disconnect()

    def download_attachment(self, uid: int, filename: str) -> Dict[str, Any]:
        account = get_account()
        if not account:
            return {"success": False, "message": "Chưa có tài khoản cấu hình"}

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

    def mark_email_read(self, uid: int, is_read: bool = True) -> Dict[str, Any]:
        uid = int(uid)
        flag = bool(is_read)
        mark_email_read(uid, flag, dirty=True)
        self.notifier.sync_read_flags_async([uid], flag)
        if flag:
            self._stop_new_mail_alert()
        return {"success": True}

    def mark_all_read(self, uids: Optional[List[int]] = None) -> Dict[str, Any]:
        if uids is None:
            unread = get_emails_list(filter_type="unread", limit=500)
            uids = [int(m["uid"]) for m in unread]
        else:
            uids = [int(u) for u in uids]
        if uids:
            mark_emails_read_batch(uids, True, dirty=True)
            self.notifier.sync_read_flags_async(uids, True)
        self._stop_new_mail_alert()
        return {"success": True, "count": len(uids)}

    def toggle_star(self, uid: int) -> Dict[str, Any]:
        new_state = toggle_email_star(int(uid))
        return {"success": True, "is_starred": new_state}

    def delete_email(self, uid: int) -> Dict[str, Any]:
        delete_email(int(uid))
        return {"success": True}

    # ── Send Mail (SMTP) & Attachments ────────────────────────────────────────

    def pick_attachments(self) -> Dict[str, Any]:
        if not self._window:
            return {"success": False, "files": []}
        try:
            paths = self._window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=True)
            if not paths:
                return {"success": True, "files": []}
            files = []
            for p_str in paths:
                p = Path(p_str)
                if p.exists() and p.is_file():
                    files.append({
                        "path": str(p),
                        "name": p.name,
                        "size": p.stat().st_size
                    })
            return {"success": True, "files": files}
        except Exception as e:
            return {"success": False, "message": str(e), "files": []}

    def send_email(self, to_email: str, subject: str, body_text: str,
                   cc_email: str = "", body_html: str = "",
                   attachments: Optional[List[str]] = None) -> Dict[str, Any]:
        """Gửi email qua SMTP từ tài khoản đã cấu hình"""
        account = get_account()
        if not account:
            return {"success": False, "message": "Chưa có tài khoản cấu hình"}

        smtp_host = account.get("smtp_host", "")
        smtp_port = account.get("smtp_port", 587)
        smtp_security = account.get("smtp_security", "STARTTLS")

        if not smtp_host:
            return {"success": False, "message": "Chưa cấu hình máy chủ SMTP. Vào Cài đặt để nhập thông tin SMTP."}

        client = HiepLoiSmtpClient(
            host=smtp_host,
            port=smtp_port,
            username=account["username"],
            password=account["password"],
            security=smtp_security
        )
        success, message = client.send_email(
            to_email=to_email,
            subject=subject,
            body_text=body_text,
            body_html=body_html,
            cc_email=cc_email,
            attachments=attachments or []
        )
        return {"success": success, "message": message}

    # ── Drafts ────────────────────────────────────────────────────────────────

    def save_draft(self, to_email: str, subject: str, body_text: str,
                   cc_email: str = "", draft_id: int = None) -> Dict[str, Any]:
        new_id = save_draft(to_email, subject, body_text, cc_email, draft_id=draft_id)
        return {"success": True, "id": new_id}

    def get_drafts(self) -> List[Dict[str, Any]]:
        return get_drafts()

    def delete_draft(self, draft_id: int) -> Dict[str, Any]:
        delete_draft(int(draft_id))
        return {"success": True}

    # ── Sync & Stats ──────────────────────────────────────────────────────────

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
    # 0. Kiểm tra phiên bản duy nhất (Single-Instance)
    check_single_instance()

    # 1. Khởi tạo Database
    init_db()

    # 2. Khởi chạy Notifier Server (WebSocket + UDP Beacon + Background Checker)
    notifier = NotifierService(port=8765, udp_port=45454)
    notifier.start()

    # 3. Tạo API kết nối GUI
    api = AppApi(notifier)

    # 4. Tạo icon .ico và cửa sổ WebView không viền (frameless=True)
    gui_dir = CURRENT_DIR / "gui"
    index_html = gui_dir / "index.html"
    ico_path = gui_dir / "aerion.ico"
    if not ico_path.exists():
        try:
            save_aerion_ico(ico_path)
        except Exception as e:
            print(f"Không thể tạo aerion.ico: {e}")

    saved_theme = get_setting("theme", "dark")
    init_bg = "#ffffff" if saved_theme == "light" else "#111318"

    window = webview.create_window(
        title="Aerion - HiepLoi Mail Notifier",
        url=str(index_html),
        js_api=api,
        width=1240,
        height=800,
        min_size=(900, 600),
        background_color=init_bg,
        frameless=True,
        easy_drag=False,
        text_select=True,
        shadow=True
    )

    # Xả nhẹ RAM thừa sau khi cửa sổ khởi tạo xong
    threading.Timer(4.0, trim_process_memory).start()

    # Quản lý trạng thái hiển thị và tự động xả RAM khi ẩn xuống khay
    is_window_hidden = [False]

    def on_window_hidden():
        is_window_hidden[0] = True
        trim_process_memory()
        threading.Timer(0.8, trim_process_memory).start()

    def on_window_shown():
        is_window_hidden[0] = False

    # Khởi chạy luồng chạy ngầm xả RAM định kỳ mỗi 60s nếu cửa sổ đang ẩn
    start_memory_trim_daemon(lambda: is_window_hidden[0])

    # 5. Khởi tạo System Tray Icon (truyền cả on_show_callback trực tiếp)
    tray = HiepLoiTray(
        window,
        notifier,
        on_hide_callback=on_window_hidden,
        on_show_callback=on_window_shown
    )
    tray.start()
    api.set_window(window, tray, on_hide_callback=on_window_hidden, on_show_callback=on_window_shown)

    # Khi người dùng bấm vào icon taskbar để mở lại từ minimized
    window.events.restored += on_window_shown
    window.events.shown += on_window_shown

    # Callback khi có mail mới ngầm -> chớp taskbar + tray + gửi vào GUI
    def on_new_mail(mails):
        if mails:
            api.trigger_new_mail_alert()
            if is_window_hidden[0] and tray and tray.icon:
                try:
                    first = mails[0]
                    sender = first.get("sender_name") or first.get("sender_email") or "Email mới"
                    subj = first.get("subject") or "(Không có tiêu đề)"
                    msg = f"{sender}: {subj}" if len(mails) == 1 else f"Có {len(mails)} email mới (mới nhất từ {sender})"
                    tray.icon.notify(msg[:200], "Aerion - Có thư mới")
                except Exception:
                    pass
        if api._window:
            try:
                js_code = f"if(window.onNewMailsReceived) {{ window.onNewMailsReceived({json.dumps(mails, ensure_ascii=False)}); }}"
                api._window.evaluate_js(js_code)
            except Exception as e:
                print(f"Lỗi evaluate_js: {e}")

    notifier.on_new_mail_callback = on_new_mail

    def on_closing():
        window.hide()
        on_window_hidden()
        if tray.icon:
            tray.icon.notify("Aerion đang chạy ngầm trong khay hệ thống.", "Aerion Mail Sync")
        return False

    window.events.closing += on_closing

    try:
        start_kwargs = {"debug": False}
        if ico_path.exists():
            start_kwargs["icon"] = str(ico_path)
        webview.start(**start_kwargs)
    finally:
        if tray.icon:
            tray.icon.stop()
        notifier.stop()

if __name__ == "__main__":
    main()

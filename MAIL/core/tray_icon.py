import os
import sys
import time
import threading
from pathlib import Path
from PIL import Image, ImageDraw

import pystray
from pystray import MenuItem as item


def create_tray_image(size: int = 64, alert: bool = False):
    """Tạo icon hình phong bì màu cam Aerion độ nét cao (có chế độ nhấp nháy cảnh báo)"""
    image = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    dc = ImageDraw.Draw(image)
    s = size / 64.0

    # Nền bo tròn: cam Aerion bình thường hoặc đỏ/vàng rực khi có mail mới
    bg = (239, 68, 68, 255) if alert else (255, 107, 53, 255)
    dc.rounded_rectangle(
        [int(2 * s), int(2 * s), int(62 * s), int(62 * s)],
        radius=max(4, int(14 * s)),
        fill=bg
    )

    # Vẽ hình phong bì trắng bên trong
    white = (255, 255, 255, 255)
    dc.rounded_rectangle(
        [int(12 * s), int(18 * s), int(52 * s), int(46 * s)],
        radius=max(2, int(4 * s)),
        fill=white
    )
    dc.polygon(
        [(int(12 * s), int(20 * s)), (int(32 * s), int(34 * s)), (int(52 * s), int(20 * s))],
        fill=(240, 240, 240, 255)
    )
    dc.line(
        [(int(12 * s), int(20 * s)), (int(32 * s), int(34 * s)), (int(52 * s), int(20 * s))],
        fill=bg,
        width=max(1, int(2 * s))
    )

    if alert:
        # Chấm vàng nổi bật ở góc trên bên phải
        dc.ellipse(
            [int(42 * s), int(4 * s), int(60 * s), int(22 * s)],
            fill=(250, 204, 21, 255),
            outline=(255, 255, 255, 255),
            width=max(1, int(2 * s))
        )

    return image


def save_aerion_ico(target_path: Path):
    """Tạo file .ico nhiều kích thước cho cửa sổ Windows và EXE"""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    base = create_tray_image(size=256, alert=False)
    base.save(str(target_path), format='ICO', sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128)])


class HiepLoiTray:
    def __init__(self, window, notifier_service, on_hide_callback=None, on_show_callback=None):
        self.window = window
        self.notifier = notifier_service
        self.on_hide_callback = on_hide_callback
        self.on_show_callback = on_show_callback
        self.icon = None
        self.running = False
        self._normal_img = create_tray_image(64, alert=False)
        self._alert_img = create_tray_image(64, alert=True)
        self._alert_active = False
        self._blink_thread = None

    def on_show_window(self, icon=None, item=None):
        if self.on_show_callback:
            try:
                self.on_show_callback()
            except Exception:
                pass
        if self.window:
            self.window.show()
            self.window.restore()

    def on_hide_window(self, icon=None, item=None):
        if self.window:
            self.window.hide()
            if self.on_hide_callback:
                try:
                    self.on_hide_callback()
                except Exception:
                    pass
            if self.icon:
                self.icon.notify(
                    "Aerion đang chạy ngầm trong khay hệ thống.",
                    "Aerion Mail Sync"
                )

    def on_sync_now(self, icon=None, item=None):
        if self.notifier:
            self.notifier.check_new_emails_now()
            if self.icon:
                self.icon.notify("Đã bắt đầu đồng bộ thư mới.", "Aerion Mail Sync")

    def on_exit(self, icon=None, item=None):
        self.running = False
        self._alert_active = False
        if self.icon:
            self.icon.stop()
        if self.notifier:
            self.notifier.stop()
        if self.window:
            self.window.destroy()
        os._exit(0)

    def get_devices_text(self, item=None):
        count = len(self.notifier.active_websockets) if self.notifier else 0
        return f"Thiết bị Android: {count} đang kết nối"

    def set_new_mail_alert(self, active: bool, unread_count: int = 0):
        """Bật/tắt nhấp nháy icon khay hệ thống khi có mail mới chưa xem"""
        self._alert_active = bool(active)
        if self.icon:
            try:
                if unread_count > 0:
                    self.icon.title = f"Aerion Mail ({unread_count} thư chưa đọc)"
                else:
                    self.icon.title = "Aerion - HiepLoi Mail Notifier"
            except Exception:
                pass

        if active and (self._blink_thread is None or not self._blink_thread.is_alive()):
            def blink_worker():
                toggle = False
                while self.running and self._alert_active:
                    toggle = not toggle
                    if self.icon:
                        try:
                            self.icon.icon = self._alert_img if toggle else self._normal_img
                        except Exception:
                            pass
                    time.sleep(0.55)
                if self.icon:
                    try:
                        self.icon.icon = self._normal_img
                    except Exception:
                        pass

            self._blink_thread = threading.Thread(target=blink_worker, daemon=True, name="TrayBlinkThread")
            self._blink_thread.start()
        elif not active and self.icon:
            try:
                self.icon.icon = self._normal_img
            except Exception:
                pass

    def start(self):
        menu = pystray.Menu(
            item('Mở Aerion Mail', self.on_show_window, default=True),
            item('Đồng bộ mail ngay', self.on_sync_now),
            pystray.Menu.SEPARATOR,
            item(self.get_devices_text, lambda: None, enabled=False),
            item('Thu nhỏ về khay (Ẩn)', self.on_hide_window),
            pystray.Menu.SEPARATOR,
            item('Thoát ứng dụng', self.on_exit)
        )

        self.icon = pystray.Icon("HiepLoiMail", self._normal_img, "Aerion - HiepLoi Mail Notifier", menu)
        self.running = True

        t = threading.Thread(target=self.icon.run, daemon=True, name="TrayIconThread")
        t.start()

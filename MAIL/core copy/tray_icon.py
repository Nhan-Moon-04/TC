import os
import sys
import threading
from pathlib import Path
from PIL import Image, ImageDraw

import pystray
from pystray import MenuItem as item

def create_tray_image():
    """Tạo icon hình phong bì màu cam Aerion độ nét cao"""
    width = 64
    height = 64
    image = Image.new('RGBA', (width, height), (0, 0, 0, 0))
    dc = ImageDraw.Draw(image)
    
    # Nền bo tròn màu cam Aerion
    orange = (255, 107, 53, 255)
    dc.rounded_rectangle([2, 2, width - 2, height - 2], radius=14, fill=orange)
    
    # Vẽ hình phong bì trắng bên trong
    white = (255, 255, 255, 255)
    # Thân phong bì
    dc.rounded_rectangle([12, 18, 52, 46], radius=4, fill=white)
    # Nắp phong bì
    dc.polygon([(12, 20), (32, 34), (52, 20)], fill=(240, 240, 240, 255))
    dc.line([(12, 20), (32, 34), (52, 20)], fill=orange, width=2)
    
    return image

class HiepLoiTray:
    def __init__(self, window, notifier_service):
        self.window = window
        self.notifier = notifier_service
        self.icon = None
        self.running = False

    def on_show_window(self, icon=None, item=None):
        if self.window:
            self.window.show()
            self.window.restore()

    def on_hide_window(self, icon=None, item=None):
        if self.window:
            self.window.hide()
            if self.icon:
                self.icon.notify(
                    "HiepLoi Mail đang chạy ngầm trong khay hệ thống.",
                    "Aerion Mail Sync"
                )

    def on_sync_now(self, icon=None, item=None):
        if self.notifier:
            self.notifier.check_new_emails_now()
            if self.icon:
                self.icon.notify("Đã bắt đầu đồng bộ thư mới.", "Aerion Mail Sync")

    def on_exit(self, icon=None, item=None):
        self.running = False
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

    def start(self):
        image = create_tray_image()
        
        menu = pystray.Menu(
            item('Mở Aerion Mail', self.on_show_window, default=True),
            item('Đồng bộ mail ngay', self.on_sync_now),
            pystray.Menu.SEPARATOR,
            item(self.get_devices_text, lambda: None, enabled=False),
            item('Thu nhỏ về khay (Ẩn)', self.on_hide_window),
            pystray.Menu.SEPARATOR,
            item('Thoát ứng dụng', self.on_exit)
        )
        
        self.icon = pystray.Icon("HiepLoiMail", image, "Aerion - HiepLoi Mail Notifier", menu)
        self.running = True
        
        t = threading.Thread(target=self.icon.run, daemon=True, name="TrayIconThread")
        t.start()

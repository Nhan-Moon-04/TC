import os
import sys
import time
import json
import socket
import asyncio
import threading
from typing import Set, Dict, Any, List, Optional
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
import uvicorn

from core.database import (
    get_account, get_emails_list, get_email_full, get_latest_uid,
    upsert_email_header, upsert_email_detail, get_stats, mark_email_read
)
from core.imap_client import HiepLoiImapClient

UDP_BEACON_PORT = 45454
WS_SERVER_PORT = 8765

def get_local_ip() -> str:
    """Lấy địa chỉ IP nội bộ của máy tính trong mạng LAN"""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # Không thực sự gửi gói tin ra ngoài, chỉ mượn socket routing để lấy IP interface đang kết nối
        s.connect(('8.8.8.8', 80))
        ip = s.getsockname()[0]
    except Exception:
        try:
            ip = socket.gethostbyname(socket.gethostname())
        except Exception:
            ip = "127.0.0.1"
    finally:
        s.close()
    return ip

class NotifierService:
    def __init__(self, port: int = WS_SERVER_PORT, udp_port: int = UDP_BEACON_PORT):
        self.port = port
        self.udp_port = udp_port
        self.active_websockets: Set[WebSocket] = set()
        self.running = False
        self.loop: Optional[asyncio.AbstractEventLoop] = None
        self.app = FastAPI(title="HiepLoi Mail Notifier Server")
        self.setup_routes()
        self.on_new_mail_callback = None
        self.last_check_time = 0
        self.last_check_status = "Chưa kiểm tra"
        self.is_checking = False

    def setup_routes(self):
        @self.app.on_event("startup")
        async def on_startup():
            self.loop = asyncio.get_running_loop()
            print(f"[NotifierServer] Event loop captured: {self.loop}")

        # Cho phép CORS để Android app / WebView gọi vào thoải mái
        self.app.add_middleware(
            CORSMiddleware,
            allow_origins=["*"],
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

        @self.app.get("/api/status")
        async def api_status():
            account = get_account()
            stats = get_stats()
            return {
                "status": "online",
                "pc_name": socket.gethostname(),
                "local_ip": get_local_ip(),
                "port": self.port,
                "connected_devices": len(self.active_websockets),
                "has_account": account is not None,
                "email": account["username"] if account else "",
                "total_emails": stats["total"],
                "unread_emails": stats["unread"],
                "last_check_time": self.last_check_time,
                "last_check_status": self.last_check_status
            }

        @self.app.get("/api/emails")
        async def api_get_emails(filter: str = "all", search: str = "", limit: int = 50):
            return get_emails_list(filter_type=filter, search=search, limit=limit)

        @self.app.get("/api/emails/{uid}")
        async def api_get_email_detail(uid: int):
            data = get_email_full(uid)
            if not data:
                raise HTTPException(status_code=404, detail="Email không tồn tại trong cache")
            mark_email_read(uid, True)
            return data

        @self.app.get("/api/download/{uid}/{filename}")
        async def api_download_attachment(uid: int, filename: str):
            account = get_account()
            if not account:
                raise HTTPException(status_code=400, detail="Chưa cấu hình tài khoản")
            
            client = HiepLoiImapClient(
                host=account["host"],
                port=account["port"],
                username=account["username"],
                password=account["password"],
                security=account["security"]
            )
            success, msg = client.connect()
            if not success:
                raise HTTPException(status_code=500, detail=msg)
            
            temp_dir = Path(os.getenv("TEMP", "C:/Windows/Temp")) / "hieploi_attachments"
            temp_dir.mkdir(parents=True, exist_ok=True)
            ok, path = client.download_attachment(uid, filename, str(temp_dir))
            client.disconnect()
            
            if not ok:
                raise HTTPException(status_code=404, detail=path)
                
            return FileResponse(path, filename=filename)

        @self.app.post("/api/test-notify")
        async def api_test_notify():
            sample_mail = {
                "uid": 999999,
                "subject": "🔔 Thử nghiệm thông báo HiepLoi Mail",
                "sender_name": "Hệ thống HiepLoi",
                "sender_email": "system@hieploivn.com",
                "date_str": "Vừa xong",
                "has_attachments": False,
                "snippet": "Kết nối giữa máy tính và điện thoại Android hoạt động rất tốt!"
            }
            count = await self.broadcast_event("NEW_MAIL", {"mail": sample_mail, "is_test": True})
            return {"success": True, "notified_clients": count}

        @self.app.websocket("/ws")
        async def websocket_endpoint(websocket: WebSocket):
            await websocket.accept()
            self.active_websockets.add(websocket)
            client_ip = websocket.client.host if websocket.client else "unknown"
            print(f"[WebSocket] Client connected from {client_ip}. Total active clients: {len(self.active_websockets)}")
            try:
                # Gửi thông điệp chào mừng và thông tin trạng thái ban đầu
                stats = get_stats()
                account = get_account()
                await websocket.send_text(json.dumps({
                    "event": "CONNECTED",
                    "pc_name": socket.gethostname(),
                    "email": account["username"] if account else "",
                    "stats": stats,
                    "timestamp": int(time.time())
                }))
                
                while True:
                    data = await websocket.receive_text()
                    try:
                        msg = json.loads(data)
                        cmd = msg.get("cmd")
                        if cmd == "PING":
                            await websocket.send_text(json.dumps({"event": "PONG", "timestamp": int(time.time())}))
                        elif cmd == "GET_STATUS":
                            await websocket.send_text(json.dumps({
                                "event": "STATUS",
                                "stats": get_stats(),
                                "last_check": self.last_check_status
                            }))
                    except Exception:
                        pass
            except WebSocketDisconnect:
                pass
            finally:
                self.active_websockets.discard(websocket)
                print(f"[WebSocket] Client {client_ip} disconnected. Remaining active clients: {len(self.active_websockets)}")

    async def broadcast_event(self, event_name: str, payload: Dict[str, Any]) -> int:
        """Gửi thông điệp tới tất cả các thiết bị Android đang kết nối qua WebSocket"""
        message = json.dumps({"event": event_name, **payload}, ensure_ascii=False)
        dead_clients = set()
        count = 0
        for ws in list(self.active_websockets):
            try:
                await ws.send_text(message)
                count += 1
            except Exception:
                dead_clients.add(ws)
        for dead in dead_clients:
            self.active_websockets.discard(dead)
        mail_subj = payload.get("mail", {}).get("subject", "") if "mail" in payload else ""
        print(f"[broadcast_event] Sent {event_name} to {count} connected Android client(s). Subject: {mail_subj}")
        return count

    def broadcast_sync(self, event_name: str, payload: Dict[str, Any]):
        """Helper gọi broadcast từ worker thread sang uvicorn asyncio event loop"""
        try:
            if self.loop and self.loop.is_running():
                asyncio.run_coroutine_threadsafe(self.broadcast_event(event_name, payload), self.loop)
            else:
                print(f"[broadcast_sync] Warning: Event loop not ready or not running (loop={self.loop})")
        except Exception as e:
            print(f"[broadcast_sync] Error broadcasting {event_name}: {e}")

    def start_udp_beacon(self):
        """Chạy luồng phát UDP Broadcast định kỳ trong mạng LAN để Android tự tìm thấy PC"""
        def beacon_worker():
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.settimeout(2.0)
            
            while self.running:
                try:
                    local_ip = get_local_ip()
                    account = get_account()
                    beacon_payload = json.dumps({
                        "app": "HIEPLOI_MAIL_SYNC",
                        "server_ip": local_ip,
                        "port": self.port,
                        "pc_name": socket.gethostname(),
                        "email": account["username"] if account else "",
                        "timestamp": int(time.time())
                    }).encode("utf-8")
                    
                    sock.sendto(beacon_payload, ("<broadcast>", self.udp_port))
                except Exception as e:
                    # Trong một số mạng chặn 255.255.255.255, thử gửi trực tiếp tới subnet
                    try:
                        sock.sendto(beacon_payload, ("255.255.255.255", self.udp_port))
                    except Exception:
                        pass
                time.sleep(3.0) # Phát tín hiệu mỗi 3 giây
                
            try:
                sock.close()
            except Exception:
                pass

        t = threading.Thread(target=beacon_worker, daemon=True, name="UDP_Beacon_Thread")
        t.start()

    def start_mail_checker_daemon(self):
        """Luồng chạy ngầm liên tục kiểm tra email mới từ IMAP server"""
        def worker():
            while self.running:
                try:
                    account = get_account()
                    if account and account.get("username") and account.get("password"):
                        interval = account.get("check_interval", 20)
                        self.check_new_emails_now(account)
                    else:
                        interval = 20
                except Exception as e:
                    print(f"Lỗi trong Mail Checker Daemon: {e}")
                    interval = 20
                    
                # Ngủ ngắt quãng để phản hồi thoát nhanh khi app đóng
                for _ in range(int(interval)):
                    if not self.running:
                        break
                    time.sleep(1)

        t = threading.Thread(target=worker, daemon=True, name="Mail_Checker_Daemon")
        t.start()

    def check_new_emails_now(self, account: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Đồng bộ và kiểm tra email mới ngay lập tức"""
        if self.is_checking:
            return {"status": "busy", "message": "Đang trong quá trình đồng bộ..."}
            
        self.is_checking = True
        if not account:
            account = get_account()
        if not account:
            self.is_checking = False
            return {"status": "error", "message": "Chưa có tài khoản"}

        try:
            client = HiepLoiImapClient(
                host=account["host"],
                port=account["port"],
                username=account["username"],
                password=account["password"],
                security=account["security"]
            )
            success, msg = client.connect()
            if not success:
                self.last_check_status = f"Lỗi: {msg}"
                self.is_checking = False
                return {"status": "error", "message": msg}

            latest_known_uid = get_latest_uid()
            # Lấy 100 email mới nhất
            headers = client.fetch_all_headers(limit=100)
            new_mails = []
            
            for h in headers:
                uid = h["uid"]
                if uid > latest_known_uid and latest_known_uid > 0:
                    new_mails.append(h)
                upsert_email_header(h)
                
            client.disconnect()
            
            self.last_check_time = int(time.time())
            self.last_check_status = f"Đồng bộ thành công lúc {time.strftime('%H:%M:%S')}"
            
            # Nếu có mail mới -> Phát thông báo tới Android và giao diện EXE
            if new_mails:
                for mail in new_mails:
                    self.broadcast_sync("NEW_MAIL", {
                        "mail": mail,
                        "total_new": len(new_mails)
                    })
                    
            if self.on_new_mail_callback:
                try:
                    self.on_new_mail_callback(new_mails)
                except Exception:
                    pass
                    
            return {"status": "ok", "new_count": len(new_mails), "total": len(headers)}
        except Exception as e:
            self.last_check_status = f"Lỗi: {str(e)}"
            return {"status": "error", "message": str(e)}
        finally:
            self.is_checking = False

    def start(self):
        """Khởi chạy toàn bộ dịch vụ server, UDP beacon và background worker"""
        self.running = True
        self.start_udp_beacon()
        self.start_mail_checker_daemon()

        def run_uvicorn():
            # Chạy máy chủ ASGI trên 0.0.0.0 để điện thoại cùng LAN kết nối được
            config = uvicorn.Config(
                app=self.app,
                host="0.0.0.0",
                port=self.port,
                log_level="warning",
                access_log=False
            )
            server = uvicorn.Server(config)
            server.run()

        t = threading.Thread(target=run_uvicorn, daemon=True, name="Uvicorn_Server")
        t.start()

    def stop(self):
        self.running = False

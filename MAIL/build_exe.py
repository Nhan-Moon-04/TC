import os
import sys
import subprocess
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

def build():
    print("=" * 60)
    print("Starting PyInstaller build for HiepLoiMail.exe...")
    print("=" * 60)

    gui_path = BASE_DIR / "gui"
    main_script = BASE_DIR / "main.py"
    ico_path = gui_path / "aerion.ico"
    add_data_arg = f"{str(gui_path)};gui"

    # Đảm bảo file icon tồn tại trước khi đóng gói
    if not ico_path.exists():
        from core.tray_icon import save_aerion_ico
        save_aerion_ico(ico_path)

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--name=HiepLoiMail",
        "--onefile",
        "--noconsole",
        f"--icon={str(ico_path)}",
        f"--add-data={add_data_arg}",
        # uvicorn & websocket
        "--hidden-import=uvicorn.logging",
        "--hidden-import=uvicorn.loops",
        "--hidden-import=uvicorn.loops.auto",
        "--hidden-import=uvicorn.protocols",
        "--hidden-import=uvicorn.protocols.http",
        "--hidden-import=uvicorn.protocols.http.auto",
        "--hidden-import=uvicorn.protocols.websockets",
        "--hidden-import=uvicorn.protocols.websockets.auto",
        "--hidden-import=uvicorn.lifespan",
        "--hidden-import=uvicorn.lifespan.on",
        # email / SMTP
        "--hidden-import=email",
        "--hidden-import=email.mime",
        "--hidden-import=email.mime.text",
        "--hidden-import=email.mime.multipart",
        "--hidden-import=email.mime.base",
        "--hidden-import=email.mime.application",
        "--hidden-import=email.encoders",
        "--hidden-import=smtplib",
        "--hidden-import=ssl",
        # IMAP
        "--hidden-import=imaplib",
        # core modules
        "--hidden-import=core.smtp_client",
        "--hidden-import=core.imap_client",
        "--hidden-import=core.database",
        "--hidden-import=core.notifier_server",
        "--hidden-import=core.tray_icon",
        # tray
        "--hidden-import=pystray",
        "--hidden-import=pystray._win32",
        "--hidden-import=PIL",
        "--hidden-import=PIL.Image",
        # misc
        "--hidden-import=clr",
        "--hidden-import=pythonnet",
        "--clean",
        str(main_script)
    ]

    print("Running: PyInstaller --name=HiepLoiMail --onefile ...")
    result = subprocess.run(cmd, cwd=str(BASE_DIR))

    if result.returncode == 0:
        exe_path = BASE_DIR / "dist" / "HiepLoiMail.exe"
        if exe_path.exists():
            file_size_mb = exe_path.stat().st_size / (1024 * 1024)
            print("\n" + "=" * 60)
            print("BUILD SUCCESSFUL!")
            print(f"Executable: {exe_path}")
            print(f"Size: {file_size_mb:.2f} MB")
            print("=" * 60)
            return True
    print("\nBuild FAILED.")
    return False

if __name__ == "__main__":
    build()

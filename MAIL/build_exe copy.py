import os
import sys
import shutil
import subprocess
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

def build():
    print("=" * 60)
    print("Starting PyInstaller build for HiepLoiMail.exe...")
    print("=" * 60)

    gui_path = BASE_DIR / "gui"
    main_script = BASE_DIR / "main.py"
    
    # Chuẩn bị lệnh PyInstaller
    # --noconsole: ẩn cửa sổ cmd đen khi chạy app
    # --onefile: gom thành đúng 1 file exe duy nhất
    # --add-data: đóng gói toàn bộ thư mục gui (html, css, js) vào trong exe
    add_data_arg = f"{str(gui_path)};gui"
    
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--name=HiepLoiMail",
        "--onefile",
        "--noconsole",
        f"--add-data={add_data_arg}",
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
        "--hidden-import=email.mime",
        "--hidden-import=email.mime.text",
        "--hidden-import=email.mime.multipart",
        "--hidden-import=clr",
        "--hidden-import=pythonnet",
        "--hidden-import=pystray",
        "--hidden-import=pystray._win32",
        "--hidden-import=PIL",
        "--hidden-import=PIL.Image",
        "--clean",
        str(main_script)
    ]

    print(f"Đang thực thi: {' '.join(cmd)}")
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
    print("\nBuild failed.")
    return False

if __name__ == "__main__":
    build()

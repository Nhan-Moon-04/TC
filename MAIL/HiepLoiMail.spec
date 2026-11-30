# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['D:\\CODE\\MAIL\\main.py'],
    pathex=[],
    binaries=[],
    datas=[('D:\\CODE\\MAIL\\gui', 'gui')],
    hiddenimports=['uvicorn.logging', 'uvicorn.loops', 'uvicorn.loops.auto', 'uvicorn.protocols', 'uvicorn.protocols.http', 'uvicorn.protocols.http.auto', 'uvicorn.protocols.websockets', 'uvicorn.protocols.websockets.auto', 'uvicorn.lifespan', 'uvicorn.lifespan.on', 'email', 'email.mime', 'email.mime.text', 'email.mime.multipart', 'email.mime.base', 'email.mime.application', 'email.encoders', 'smtplib', 'ssl', 'imaplib', 'core.smtp_client', 'core.imap_client', 'core.database', 'core.notifier_server', 'core.tray_icon', 'pystray', 'pystray._win32', 'PIL', 'PIL.Image', 'clr', 'pythonnet'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='HiepLoiMail',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['D:\\CODE\\MAIL\\gui\\aerion.ico'],
)

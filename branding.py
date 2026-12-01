"""One application identity for Windows, Qt windows, shortcuts and notifications."""
import atexit
import ctypes
import os
from pathlib import Path
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon, QPainter, QPainterPath, QPixmap
from core import APP_DISPLAY, APP_ID, RESOURCE_DIR

_native_icons = {}


def app_icon():
    return QIcon(str(RESOURCE_DIR / "assets" / "logo.ico"))


def brand_pixmap(size=64, light=False, studio=False):
    name = "studio.png" if studio else ("avatar.png" if light else "avatar-dark.png")
    original = QPixmap(str(RESOURCE_DIR / "assets" / name))
    result = QPixmap(size, size)
    result.fill(Qt.GlobalColor.transparent)
    painter = QPainter(result)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    clip = QPainterPath()
    clip.addEllipse(0, 0, size, size)
    painter.setClipPath(clip)
    painter.drawPixmap(0, 0, size, size, original)
    painter.end()
    return result


def configure_windows_identity(register=False):
    if os.name != "nt":
        return
    shell = ctypes.windll.shell32
    shell.SetCurrentProcessExplicitAppUserModelID.argtypes = [ctypes.c_wchar_p]
    shell.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    if register:
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\Classes\AppUserModelId\{APP_ID}") as key:
            winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, APP_DISPLAY)
            winreg.SetValueEx(key, "IconUri", 0, winreg.REG_SZ, str(RESOURCE_DIR / "assets" / "logo.ico"))


def set_window_brand(widget):
    widget.setWindowIcon(app_icon())
    if os.name != "nt" or os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        return
    # Explicit HICONs also cover dialogs and Windows' Alt-Tab/taskbar previews.
    from ctypes import wintypes
    api = ctypes.windll.user32
    api.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT,
                              ctypes.c_int, ctypes.c_int, wintypes.UINT]
    api.LoadImageW.restype = wintypes.HANDLE
    api.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    api.SendMessageW.restype = wintypes.LPARAM
    for kind, size in ((0, 16), (1, 48)):
        if size not in _native_icons:
            _native_icons[size] = api.LoadImageW(None, str(RESOURCE_DIR / "assets" / "logo.ico"), 1, size, size, 0x10)
        icon = _native_icons[size]
        if icon:
            api.SendMessageW(int(widget.winId()), 0x80, kind, icon)


@atexit.register
def _release_icons():
    if os.name == "nt":
        destroy = ctypes.windll.user32.DestroyIcon
        destroy.argtypes = [ctypes.c_void_p]
        for icon in _native_icons.values():
            destroy(icon)

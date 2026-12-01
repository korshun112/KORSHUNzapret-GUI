"""Windows integration, independent of Qt so command handling can be tested."""
from __future__ import annotations

import ctypes
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import psutil

VERSION = "2.0.1"
APP_NAME = "KORSHUN ZAPRET"
APP_DISPLAY = APP_NAME
APP_ID = "KORSHUN.ZAPRET.2"
SERVICE = "KORSHUNZapret"
BOT_URL = "https://t.me/korshunbotsBOT"
SITE_URL = "https://korshunbots.ru"
APP_DIR = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).parent
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
DATA_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "KORSHUNZapret"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class AppError(RuntimeError):
    pass


class Settings:
    def __init__(self, path: Path | None = None):
        self.path = path or DATA_DIR / "settings.json"
        self.values = {}
        self.warning = ""
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("ожидался JSON-объект")
            self.values = data
        except FileNotFoundError:
            pass
        except (ValueError, OSError) as exc:
            self.warning = f"Не удалось прочитать настройки: {exc}"

    def get(self, key, default=None):
        return self.values.get(key, default)

    def save(self, **values):
        updated = {**self.values, **values}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix="settings-", suffix=".tmp", dir=self.path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(updated, stream, ensure_ascii=False, indent=2)
            os.replace(name, self.path)
            self.values = updated
        finally:
            Path(name).unlink(missing_ok=True)


def find_zapret(path: Path) -> Path | None:
    path = Path(path)
    candidates = [path, path / 'zapret', path / '_internal/vendor/zapret', path / '_internal/zapret', path / 'vendor/zapret']
    if path.is_dir():
        for child in path.iterdir():
            if child.is_dir():
                candidates.extend([child, child / 'zapret', child / '_internal/vendor/zapret', child / '_internal/zapret'])
    return next((p for p in candidates if (p / 'bin/winws.exe').is_file() and any(p.glob('general*.bat'))), None)


def default_zapret() -> Path:
    for path in (APP_DIR / "zapret", RESOURCE_DIR / "vendor" / "zapret"):
        if (path / "bin" / "winws.exe").is_file():
            return path
    return RESOURCE_DIR / "vendor" / "zapret"


def strategies(root: Path) -> list[Path]:
    def order(path):
        value = path.stem.upper()
        if value == "GENERAL":
            return (0, 0, "")
        alternative = re.fullmatch(r"GENERAL \(ALT(\d*)\)", value)
        if alternative:
            return (1, int(alternative[1] or "1"), "")
        for group, family in ((2, "FAKE TLS AUTO"), (3, "SIMPLE FAKE")):
            if family in value:
                number = re.search(r"ALT(\d*)", value)
                return (group, int(number[1] or "1") if number else 0, value)
        return (4 if "EXP" in value else 5, 0, value)
    return sorted((p for p in root.glob("*.bat") if p.stem.lower().startswith("general")), key=order)


def _ports(value: str) -> str:
    value = value.strip().replace(" ", "")
    if not re.fullmatch(r"\d+(?:-\d+)?(?:,\d+(?:-\d+)?)*", value):
        raise AppError("Некорректный диапазон портов Game Filter.")
    for item in value.split(","):
        bounds = [int(x) for x in item.split("-")]
        if not all(1 <= n <= 65535 for n in bounds) or bounds[0] > bounds[-1]:
            raise AppError("Порты Game Filter должны быть в диапазоне 1–65535.")
    return value


def game_filter(root: Path) -> dict[str, str]:
    values = {"mode": "disabled", "tcp": "1024-65535", "udp": "1024-65535"}
    flag = root / "utils" / "game_filter.enabled"
    if flag.exists():
        for line in flag.read_text(encoding="utf-8-sig").splitlines():
            key, _, value = line.partition("=")
            key = key.strip().lower()
            if key == "mode":
                values["mode"] = value.strip().lower()
            elif key in ("all", "tcp", "udp") and not value.strip():
                values["mode"] = key
            elif key in ("tcp", "udp"):
                values[key] = _ports(value)
    mode = values["mode"]
    return {"GameFilterTCP": values["tcp"] if mode in ("all", "tcp") else "12",
            "GameFilterUDP": values["udp"] if mode in ("all", "udp") else "12"}


def split_windows(command: str) -> list[str]:
    """Use Windows' parser, preserving Unicode paths, literal ! and backslashes."""
    from ctypes import wintypes
    argc = ctypes.c_int()
    fn = ctypes.windll.shell32.CommandLineToArgvW
    fn.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_int)]
    fn.restype = ctypes.POINTER(wintypes.LPWSTR)
    argv = fn(command, ctypes.byref(argc))
    if not argv:
        raise ctypes.WinError()
    try:
        return [argv[i] for i in range(argc.value)]
    finally:
        free = ctypes.windll.kernel32.LocalFree
        free.argtypes = [ctypes.c_void_p]
        free.restype = ctypes.c_void_p
        free(argv)


def strategy_command(root: Path, strategy: Path) -> list[str]:
    root = root.resolve()
    strategy = strategy.resolve()
    if strategy.parent != root or strategy not in strategies(root):
        raise AppError("Выбери стратегию general*.bat из папки zapret.")
    text = strategy.read_text(encoding="utf-8-sig")
    logical = re.sub(r"\^\s*\r?\n", " ", text)
    commands = [line for line in logical.splitlines()
                if re.match(r"\s*start\s", line, re.I) and re.search(r'winws\.exe"', line, re.I)]
    if len(commands) != 1:
        raise AppError("В стратегии должна быть одна команда start с winws.exe.")
    arguments = re.split(r'winws\.exe"', commands[0], maxsplit=1, flags=re.I)[1].strip()
    values = {"BIN": str(root / "bin") + "\\", "LISTS": str(root / "lists") + "\\",
              **game_filter(root)}
    def expand(match):
        key = next((k for k in values if k.lower() == match[1].lower()), None)
        if key is None:
            raise AppError(f"Неизвестная переменная в стратегии: %{match[1]}%")
        return values[key]
    arguments = re.sub(r"%([^%]+)%", expand, arguments)
    tokens = split_windows("winws.exe " + arguments)[1:]
    if not tokens or any(not token.startswith("--") for token in tokens):
        raise AppError("Неподдерживаемый формат параметров стратегии.")
    for token in tokens:
        key, _, value = token.partition("=")
        if key in ("--hostlist", "--hostlist-exclude", "--ipset", "--ipset-exclude") or (
            key.startswith("--dpi-desync-") and "\\" in value
        ):
            if not Path(value).is_file():
                raise AppError(f"Не найден файл стратегии: {value}")
    executable = root / "bin" / "winws.exe"
    if not executable.is_file() or not (root / "bin" / "WinDivert64.sys").is_file():
        raise AppError("В папке zapret отсутствует winws.exe или драйвер WinDivert64.sys.")
    return [str(executable), *tokens]


def is_admin() -> bool:
    return os.name == "nt" and bool(ctypes.windll.shell32.IsUserAnAdmin())


def run_command(args, timeout=20) -> subprocess.CompletedProcess:
    result = subprocess.run(args, capture_output=True, creationflags=NO_WINDOW, timeout=timeout)
    if result.returncode:
        output = (result.stdout + result.stderr).decode("oem", errors="replace").strip()
        raise AppError(f"Команда завершилась с кодом {result.returncode}:\n{output}")
    return result


def _service_status(name):
    """Query only fixed-size status data. Never call psutil's QueryServiceConfigW."""
    from ctypes import wintypes
    api = ctypes.WinDLL("advapi32", use_last_error=True)
    api.OpenSCManagerW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD]
    api.OpenSCManagerW.restype = wintypes.HANDLE
    api.OpenServiceW.argtypes = [wintypes.HANDLE, wintypes.LPCWSTR, wintypes.DWORD]
    api.OpenServiceW.restype = wintypes.HANDLE
    api.CloseServiceHandle.argtypes = [wintypes.HANDLE]
    api.CloseServiceHandle.restype = wintypes.BOOL
    api.QueryServiceStatusEx.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p,
                                       wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    api.QueryServiceStatusEx.restype = wintypes.BOOL
    class Status(ctypes.Structure):
        _fields_ = [(key, wintypes.DWORD) for key in (
            "service_type", "state", "controls", "win32_exit", "service_exit",
            "checkpoint", "wait_hint", "pid", "flags")]
    manager = api.OpenSCManagerW(None, None, 1)
    if not manager:
        raise ctypes.WinError(ctypes.get_last_error())
    service = None
    try:
        service = api.OpenServiceW(manager, name, 4)
        if not service:
            error = ctypes.get_last_error()
            if error in (1060, 1072):
                return None
            raise ctypes.WinError(error)
        status, required = Status(), wintypes.DWORD()
        if not api.QueryServiceStatusEx(service, 0, ctypes.byref(status), ctypes.sizeof(status), ctypes.byref(required)):
            raise ctypes.WinError(ctypes.get_last_error())
        return {1: "stopped", 2: "start_pending", 3: "stop_pending", 4: "running",
                5: "continue_pending", 6: "pause_pending", 7: "paused"}.get(status.state, "unknown")
    finally:
        if service:
            api.CloseServiceHandle(service)
        api.CloseServiceHandle(manager)


def _service_binpath(name):
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, rf"SYSTEM\CurrentControlSet\Services\{name}") as key:
            value, _ = winreg.QueryValueEx(key, "ImagePath")
            return os.path.expandvars(str(value))
    except FileNotFoundError:
        return ""


def service_info(name=SERVICE):
    status = _service_status(name)
    if status is None:
        return None
    return {"status": status, "binpath": _service_binpath(name)}


def _stop_owned(process):
    if process is not None and process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


class Controller:
    """Only terminate processes started by this instance; never taskkill by image name."""
    def __init__(self, log_dir: Path | None = None):
        self.process = None
        self.proxy = None
        self.log_dir = log_dir or DATA_DIR
        self.lock = threading.RLock()

    def snapshot(self):
        with self.lock:
            own_running = self.process is not None and self.process.poll() is None
            proxy_running = self.proxy is not None and self.proxy.poll() is None
            service = service_info()
            legacy = service_info("zapret")
            external = []
            for proc in psutil.process_iter(["pid", "name"]):
                try:
                    if (proc.info["name"] or "").lower() == "winws.exe" and (
                        not own_running or proc.pid != self.process.pid
                    ):
                        external.append(proc.pid)
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
            return {"running": own_running, "proxy": proxy_running, "service": service,
                    "legacy": legacy, "external": external}

    def _require_admin(self):
        if not is_admin():
            raise AppError("Для управления zapret запусти приложение от имени администратора.")

    def _spawn(self, args, cwd, filename):
        self.log_dir.mkdir(parents=True, exist_ok=True)
        path = self.log_dir / filename
        if path.exists() and path.stat().st_size > 2_000_000:
            path.replace(path.with_suffix(".previous.log"))
        with path.open("ab") as log:
            process = subprocess.Popen(args, cwd=cwd, stdin=subprocess.DEVNULL,
                                       stdout=log, stderr=log, creationflags=NO_WINDOW)
        return process

    def start(self, root: Path, strategy: Path, as_service=False):
        with self.lock:
            self._require_admin()
            command = strategy_command(root, strategy)
            state = self.snapshot()
            if state["running"] or state["external"] or (state["legacy"] and state["legacy"]["status"] != "stopped"):
                raise AppError("Уже работает winws или другая служба zapret. Сначала останови текущий запуск.")
            if state["service"] and state["service"]["status"] != "stopped":
                raise AppError("Служба уже запущена. Сначала отключи её.")
            if any(token.startswith("--dpi-desync-fooling=") and "ts" in token.partition("=")[2].split(",") for token in command):
                # The original strategy wrapper enables this for timestamp-based strategies.
                run_command(["netsh.exe", "interface", "tcp", "set", "global", "timestamps=enabled"])
            if as_service:
                binary = subprocess.list2cmdline(command)
                if state["service"]:
                    self._check_service_owner(command[0])
                    run_command(["sc.exe", "config", SERVICE, "binPath=", binary, "start=", "auto"])
                else:
                    run_command(["sc.exe", "create", SERVICE, "binPath=", binary, "start=", "auto",
                                 "type=", "own", "DisplayName=", "KORSHUN ZAPRET"])
                try:
                    run_command(["sc.exe", "start", SERVICE])
                    self._wait_service("running")
                except Exception:
                    # A failed start must not remain configured for every reboot.
                    run_command(["sc.exe", "config", SERVICE, "start=", "demand"])
                    raise
                return "Служба запущена. Стратегия включится после перезагрузки Windows."
            self.process = self._spawn(command, root / "bin", "winws.log")
            time.sleep(0.8)
            if self.process.poll() is not None:
                raise AppError(f"winws завершился с кодом {self.process.returncode}. Подробности — в журнале winws.log.")
            return "Стратегия запущена в обычном режиме."

    def _check_service_owner(self, executable=None):
        info = service_info()
        if info:
            parts = split_windows(info["binpath"])
            expected = Path(executable) if executable else None
            if not parts or (expected is not None and Path(parts[0]).resolve() != expected.resolve()):
                raise AppError("Служба KORSHUNZapret относится к другой папке. Останови и удали её из прежней копии приложения.")
        return info

    def _wait_service(self, status):
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            info = service_info()
            if info and info["status"] == status:
                return
            time.sleep(0.25)
        raise AppError(f"Служба не перешла в состояние {status}. Открой журнал и проверь состояние Windows.")

    def stop(self, root: Path, remove_service=False):
        with self.lock:
            self._require_admin()
            _stop_owned(self.process)
            info = self._check_service_owner(str(root / "bin" / "winws.exe"))
            if info and info["status"] != "stopped":
                run_command(["sc.exe", "stop", SERVICE])
                self._wait_service("stopped")
            if info:
                # Disable boot startup when the user explicitly turns bypass off.
                run_command(["sc.exe", "config", SERVICE, "start=", "demand"])
            if info and remove_service:
                run_command(["sc.exe", "delete", SERVICE])
            return "Служба удалена." if remove_service else "Обход отключён; автоматический запуск службы выключен."

    def toggle_proxy(self):
        with self.lock:
            if self.proxy is not None and self.proxy.poll() is None:
                _stop_owned(self.proxy)
                return "Прокси Telegram остановлен."
            executable = RESOURCE_DIR / "vendor" / "TgWsProxy_windows.exe"
            if not executable.is_file():
                raise AppError("Не найден TgWsProxy_windows.exe в комплекте приложения.")
            for proc in psutil.process_iter(["name"]):
                if (proc.info["name"] or "").lower() == executable.name.lower():
                    raise AppError("TgWsProxy уже запущен другой копией. Останови его перед новым запуском.")
            self.proxy = self._spawn([str(executable)], executable.parent, "telegram-proxy.log")
            time.sleep(1)
            if self.proxy.poll() is not None:
                raise AppError(f"Прокси завершился с кодом {self.proxy.returncode}. Открой telegram-proxy.log.")
            return "Прокси запущен. Для настройки открой telegram-proxy.log."

    def cleanup(self):
        with self.lock:
            _stop_owned(self.process)
            _stop_owned(self.proxy)


def create_shortcut():
    if not getattr(sys, "frozen", False):
        raise AppError("Ярлык создаётся для собранного EXE. Запусти версию из папки dist.")
    # Apostrophes in paths are doubled for PowerShell literal strings.
    exe = str(Path(sys.executable)).replace("'", "''")
    icon = str(RESOURCE_DIR / "assets" / "logo.ico").replace("'", "''")
    script = ("$w=New-Object -ComObject WScript.Shell;"
              "$d=[Environment]::GetFolderPath('Desktop');"
              "$s=$w.CreateShortcut((Join-Path $d 'KORSHUN ZAPRET.lnk'));"
              f"$s.TargetPath='{exe}';$s.WorkingDirectory=(Split-Path '{exe}');"
              f"$s.IconLocation='{icon}';$s.Save()")
    import base64
    encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
    run_command(["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded])
    return "Ярлык KORSHUN ZAPRET обновлён на рабочем столе."

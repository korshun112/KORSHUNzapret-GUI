"""Cancelable, in-process strategy calibration with verified HTTPS requests."""
from __future__ import annotations

import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from core import AppError, Controller, strategies

TARGETS = (("YouTube", "https://www.youtube.com/generate_204"),
           ("Discord", "https://discord.com/api/v10/gateway"),
           ("Telegram", "https://telegram.org"))


def probe(target, timeout=4):
    name, url = target
    started = time.monotonic()
    try:
        # A system or environment proxy would distort the comparison of strategies.
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        request = urllib.request.Request(url, headers={"User-Agent": "KORSHUNZapret", "Cache-Control": "no-cache"})
        with opener.open(request, timeout=timeout) as response:
            code = response.status
            sample = response.read(1024)
            # Reject HTML block pages where the Discord endpoint must return JSON.
            expected = code == 204 if name == "YouTube" else (b'"url"' in sample if name == "Discord" else b"telegram" in sample.lower())
            ok = 200 <= code < 400 and expected
            return {"target": name, "ok": ok, "ms": round((time.monotonic() - started) * 1000),
                    "detail": f"HTTP {code}" if ok else "Неожиданный ответ сервера"}
    except FileNotFoundError:
        return {"target": name, "ok": False, "ms": None, "error_kind": "local",
                "detail": "Не найден компонент HTTPS-проверки. Распакуй полный архив приложения заново."}
    except (OSError, ValueError, urllib.error.URLError) as exc:
        return {"target": name, "ok": False, "ms": None, "detail": str(exc)}


def measure(name, filename=None):
    with ThreadPoolExecutor(max_workers=3, thread_name_prefix="https-probe") as pool:
        checks = list(pool.map(probe, TARGETS))
    local_error = next((item for item in checks if item.get("error_kind") == "local"), None)
    if local_error:
        raise AppError(local_error["detail"])
    passing = [item["ms"] for item in checks if item["ok"]]
    return {"name": name, "file": filename, "score": len(passing), "total": len(checks),
            "ms": round(sum(passing) / len(passing)) if passing else None, "checks": checks}


def calibrate(root: Path, controller: Controller, cancelled: threading.Event, report, progress):
    controller._require_admin()
    snapshot = controller.snapshot()
    if snapshot["external"] or snapshot["running"] or (snapshot["service"] and snapshot["service"]["status"] != "stopped"):
        raise AppError("Останови текущий обход перед подбором стратегий.")
    candidates = strategies(root)
    if not candidates:
        raise AppError("В папке zapret нет стратегий.")
    results = []
    try:
        progress(0, len(candidates), "Проверяем соединение без zapret…")
        if cancelled.is_set():
            return []
        report(measure("Без zapret"))
        for index, strategy in enumerate(candidates):
            if cancelled.is_set():
                break
            progress(index, len(candidates), f"Проверяем {strategy.stem}…")
            try:
                controller.start(root, strategy)
                if cancelled.wait(1.2):
                    break
                row = measure(strategy.stem, strategy.name)
                if controller.process.poll() is not None:
                    raise AppError("Процесс стратегии завершился во время проверки.")
            except Exception as exc:
                row = {"name": strategy.stem, "file": strategy.name, "score": 0,
                       "total": len(TARGETS), "ms": None, "checks": [], "error": str(exc)}
            finally:
                # Do not stop/delete services or any unrelated winws process.
                controller.cleanup()
            results.append(row)
            report(row)
            progress(index + 1, len(candidates), f"Проверено {index + 1} из {len(candidates)}")
    finally:
        controller.cleanup()
    return sorted(results, key=lambda row: (-row["score"], row["ms"] if row["ms"] is not None else float("inf")))

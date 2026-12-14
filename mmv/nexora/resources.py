"""NEXORA resource guards — memory budget and one-heavy-engine-at-a-time."""
from __future__ import annotations

import os
import threading
from pathlib import Path

_LOCK = threading.Lock()
_HEAVY_HOLDER = ""


def total_ram_gb() -> float:
    try:
        from mmv.vyrola.estimates import total_ram_gb as ram
        return float(ram() or 0.0)
    except Exception:                                         # noqa: BLE001
        return 0.0


def free_disk_gb(path: str | Path = ".") -> float:
    try:
        stats = os.statvfs(str(path))
        return round(stats.f_bavail * stats.f_frsize / 1_073_741_824, 1)
    except OSError:                                           # pragma: no cover
        return 0.0


def check_memory_budget(needed_gb: float, *, disk_path: str | Path = ".") -> dict:
    """Refuse work that cannot fit — never crash, never fake it."""
    ram = total_ram_gb()
    disk = free_disk_gb(disk_path)
    ok_ram = ram <= 0 or needed_gb <= ram * 0.8
    ok_disk = needed_gb + 5 <= disk
    return {"ok": ok_ram and ok_disk, "ram_gb": ram, "disk_gb": disk,
            "needed_gb": needed_gb,
            "message_en": "" if ok_ram and ok_disk else
            f"Not enough resources: needs ~{needed_gb:.1f} GB (RAM {ram:.1f} GB, disk {disk:.1f} GB).",
            "message_fr": "" if ok_ram and ok_disk else
            f"Ressources insuffisantes : ~{needed_gb:.1f} Go requis (RAM {ram:.1f} Go, disque {disk:.1f} Go)."}


def one_heavy_engine_at_a_time(engine_id: str) -> dict:
    """Serialize multi-GB model engines (Phosphene, WanGP, ComfyUI)."""
    global _HEAVY_HOLDER
    with _LOCK:
        if _HEAVY_HOLDER and _HEAVY_HOLDER != engine_id:
            return {"ok": False, "holder": _HEAVY_HOLDER,
                    "message_en": f"Heavy engine '{_HEAVY_HOLDER}' is already active — wait or stop it.",
                    "message_fr": f"Le moteur lourd '{_HEAVY_HOLDER}' est déjà actif — attendez ou arrêtez-le."}
        _HEAVY_HOLDER = engine_id
        return {"ok": True, "holder": engine_id, "message_en": "", "message_fr": ""}


def release_heavy_engine(engine_id: str) -> None:
    global _HEAVY_HOLDER
    with _LOCK:
        if _HEAVY_HOLDER == engine_id:
            _HEAVY_HOLDER = ""

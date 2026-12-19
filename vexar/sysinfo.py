"""Small hardware scanner and model recommendation helper."""
from __future__ import annotations

import os
import platform
import shutil
import subprocess
from typing import Any

from . import config, model_catalog

try:
    import psutil
except ImportError:  # pragma: no cover - optional
    psutil = None


def _total_ram_gb() -> float:
    if psutil is not None:
        try:
            return round(psutil.virtual_memory().total / (1024 ** 3), 1)
        except Exception:
            pass
    try:
        if os.name == "nt":
            import ctypes

            class MemoryStatus(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            status = MemoryStatus()
            status.dwLength = ctypes.sizeof(MemoryStatus)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
            return round(status.ullTotalPhys / (1024 ** 3), 1)
    except Exception:
        pass
    return 0.0


def _cpu_name() -> str:
    name = platform.processor() or platform.machine() or "CPU"
    try:
        if os.name == "nt":
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
            ) as key:
                value, _ = winreg.QueryValueEx(key, "ProcessorNameString")
                if value:
                    name = str(value).strip()
    except Exception:
        pass
    return name


def _gpu_info() -> tuple[str, float]:
    try:
        result = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=4,
            check=False,
        )
        line = (result.stdout or "").strip().splitlines()[0] if result.stdout else ""
        if line:
            parts = [part.strip() for part in line.split(",")]
            name = parts[0]
            memory_mb = float(parts[1]) if len(parts) > 1 else 0.0
            return name, round(memory_mb / 1024, 1)
    except Exception:
        pass
    return "No NVIDIA GPU", 0.0


def scan_system() -> dict[str, Any]:
    cpu = _cpu_name()
    cores = os.cpu_count() or 1
    ram = _total_ram_gb()
    gpu, vram = _gpu_info()
    try:
        usage = shutil.disk_usage(str(config.BASE_DIR))
        disk_free = round(usage.free / (1024 ** 3), 1)
        disk_total = round(usage.total / (1024 ** 3), 1)
    except Exception:
        disk_free, disk_total = 0.0, 0.0
    one_line = (
        f"{cpu} ({cores} cores) · {ram} GB RAM · {gpu}"
        f"{f' {vram} GB VRAM' if vram else ''} · {disk_free} GB free disk"
    )
    return {
        "cpu": cpu,
        "cores": cores,
        "ram_gb": ram,
        "gpu": gpu,
        "vram_gb": vram,
        "disk_free_gb": disk_free,
        "disk_total_gb": disk_total,
        "one_line": one_line,
    }


def _tier_fits(spec: dict[str, Any], hw: dict[str, Any]) -> bool:
    if (spec.get("ram_gb", 0) <= hw["ram_gb"]) and (
        spec.get("disk_free_gb", 0) <= hw["disk_free_gb"]
    ):
        if hw["vram_gb"] >= spec.get("vram_gb", 0):
            return True
        return bool(spec.get("cpu_ok", True)) and spec.get("ram_gb", 0) <= hw["ram_gb"]
    return False


def recommend_size(models: dict[str, dict[str, Any]], hw: dict[str, Any]) -> str:
    """Pick the highest size tier that fits the PC."""
    best = "small"
    for size in model_catalog.SIZES:
        if size == "large" and hw.get("vram_gb", 0) <= 0:
            # Large models are too slow on the CPU alone.
            continue
        specs = list(models.values())
        if not specs:
            continue
        disk = sum(float(spec.get("download_gb", 0)) for spec in specs)
        if disk > hw.get("disk_free_gb", 0):
            continue
        if all(_tier_fits(spec, hw) for spec in specs):
            best = size
    return best


def evaluate_requirements(
    language: str,
    llm_size: str,
    translate_size: str,
    hw: dict[str, Any],
) -> dict[str, Any]:
    """Compare the chosen models with the PC and return a simple report."""
    specs = model_catalog.target_specs(language, llm_size, translate_size)
    total_download = round(sum(float(s.get("download_gb", 0)) for s in specs.values()), 1)
    total_ram = max((float(s.get("ram_gb", 0)) for s in specs.values()), default=0.0)
    total_vram = max((float(s.get("vram_gb", 0)) for s in specs.values()), default=0.0)
    disk_ok = hw.get("disk_free_gb", 0) >= total_download
    gpu_ok = hw.get("vram_gb", 0) >= total_vram
    ram_ok = hw.get("ram_gb", 0) >= total_ram
    warnings = []
    if not disk_ok:
        warnings.append(
            f"Not enough disk space: need {total_download} GB, free {hw.get('disk_free_gb', 0)} GB."
        )
    if not gpu_ok and not ram_ok:
        warnings.append(
            f"Not enough memory: need {total_ram} GB RAM (or {total_vram} GB GPU memory), "
            f"you have {hw.get('ram_gb', 0)} GB RAM."
        )
    elif not gpu_ok:
        warnings.append("No GPU with enough memory. The models will run on the CPU and be slower.")
    level = "ok" if disk_ok and (gpu_ok or ram_ok) else ("warn" if disk_ok else "bad")
    llm_rec = recommend_size({size: model_catalog.llm_spec(size) for size in model_catalog.SIZES}, hw)
    if model_catalog.normalize_language(language) != "en":
        tr_models = model_catalog.TRANSLATORS.get(model_catalog.normalize_language(language), {})
        tr_rec = recommend_size(tr_models, hw) if tr_models else ""
    else:
        tr_rec = ""
    return {
        "download_gb": total_download,
        "ram_gb": total_ram,
        "vram_gb": total_vram,
        "disk_ok": disk_ok,
        "ram_ok": ram_ok,
        "gpu_ok": gpu_ok,
        "level": level,
        "warnings": warnings,
        "recommended_llm": llm_rec,
        "recommended_translate": tr_rec,
    }

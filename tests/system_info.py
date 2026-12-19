from __future__ import annotations

import json
import platform
import sys
from pathlib import Path


def collect_info():
    info = {
        "timestamp_utc": __import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat(),
        "os": platform.platform(),
        "system": platform.system(),
        "release": platform.release(),
        "python": platform.python_version(),
        "architecture": platform.architecture()[0],
        "processor": platform.processor() or "unknown",
        "machine": platform.machine(),
    }
    try:
        import psutil
        info["ram_gb"] = round(psutil.virtual_memory().total / (1024**3), 2)
    except Exception:
        info["ram_gb"] = None
    try:
        import torch
        info["torch"] = torch.__version__
        info["cuda_available"] = bool(torch.cuda.is_available())
        info["cuda_device"] = torch.cuda.get_device_name(0) if torch.cuda.is_available() else None
    except Exception:
        info["torch"] = None
        info["cuda_available"] = False
        info["cuda_device"] = None
    return info


if __name__ == '__main__':
    ROOT = Path(__file__).resolve().parents[1]
    out = ROOT / 'evidence' / 'system_info.json'
    out.parent.mkdir(parents=True, exist_ok=True)
    info = collect_info()
    out.write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(info, ensure_ascii=False, indent=2))
    print(f'SAVED: {out}')

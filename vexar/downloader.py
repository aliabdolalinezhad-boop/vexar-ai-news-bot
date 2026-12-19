"""Download, verify and repair local model files directly from Hugging Face.

Files are downloaded one by one from a manifest. If a file is missing or has
the wrong size after a download, only that file is downloaded again.
Downloads can be paused, resumed, stopped, and reported with live speed.
Downloaded model folders can be deleted.
"""
from __future__ import annotations

import json
import shutil
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any

from . import config, model_catalog, settings_store
from .logging_setup import logger

MANIFEST_DIR = config.BASE_DIR / "data" / "vexar_manifests"
HF_API = "https://huggingface.co/api/models/{repo}/tree/main?recursive=true"
HF_RESOLVE = "https://huggingface.co/{repo}/resolve/main/{path}"
SKIP_FILES = (".gitattributes", "README.md", "README_CN.md", "LICENSE", "LICENSE.txt")
MIN_FREE_MB = 200

_lock = threading.Lock()
_jobs: dict[str, dict[str, Any]] = {}
_pause_events: dict[str, threading.Event] = {}
_stop_events: dict[str, threading.Event] = {}
_run_seq = 0


class _Cancelled(Exception):
    """Raised when a download is stopped by the user or by a settings change."""


def _active_targets() -> dict[str, dict[str, Any]]:
    settings = settings_store.load_settings()
    models = settings.get("models") or {}
    language = model_catalog.normalize_language(settings.get("language"))
    specs = model_catalog.target_specs(
        language,
        str(models.get("llm_size") or "medium"),
        str(models.get("translate_size") or "small"),
    )
    paths = model_catalog.target_paths(
        language,
        str(models.get("llm_size") or "medium"),
        str(models.get("translate_size") or "small"),
    )
    result = {}
    for key, spec in specs.items():
        item = dict(spec)
        item["path"] = config.BASE_DIR / paths[key]
        item["key"] = f"{language}-{key}"
        result[key] = item
    return result


def _job_id(key: str, target: str) -> str:
    return f"{key}:{target}"


def _folder_has_files(folder: Path) -> bool:
    try:
        return folder.is_dir() and any(folder.iterdir())
    except OSError:
        return False


def manifest_path(target_key: str) -> Path:
    return MANIFEST_DIR / f"{target_key}.json"


def _bundled_manifest_path(target_key: str) -> Path:
    return config.RESOURCE_DIR / "data" / "vexar_manifests" / f"{target_key}.json"


def _load_manifest(target_key: str) -> list[dict[str, Any]] | None:
    for path in (manifest_path(target_key), _bundled_manifest_path(target_key)):
        if not path.exists():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            files = data.get("files")
            if isinstance(files, list):
                return files
        except Exception:
            continue
    return None


def _save_manifest(target_key: str, repo: str, files: list[dict[str, Any]]) -> None:
    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
    manifest_path(target_key).write_text(
        json.dumps({"repo": repo, "files": files, "saved_at": time.time()}, indent=2),
        encoding="utf-8",
    )


def fetch_manifest(repo: str) -> list[dict[str, Any]]:
    """Ask the Hugging Face API for the file list and sizes."""
    url = HF_API.format(repo=repo)
    request = urllib.request.Request(url, headers={"User-Agent": "VexarAINewsBot/3.0"})
    with urllib.request.urlopen(request, timeout=30) as response:
        data = json.loads(response.read().decode("utf-8"))
    files = []
    for entry in data:
        if not isinstance(entry, dict) or entry.get("type") != "file":
            continue
        path = str(entry.get("path") or "")
        if not path or path in SKIP_FILES or path.startswith("imgs/"):
            continue
        if path.endswith((".md", ".png", ".jpg", ".jpeg", ".gif")):
            continue
        size = int(entry.get("size") or (entry.get("lfs") or {}).get("size") or 0)
        files.append({"path": path, "size": size})
    if not files:
        raise RuntimeError("The model file list is empty.")
    return files


def _get_manifest(target_key: str, repo: str) -> list[dict[str, Any]]:
    files = _load_manifest(target_key)
    if files:
        return files
    files = fetch_manifest(repo)
    _save_manifest(target_key, repo, files)
    return files


def _local_file_ok(folder: Path, item: dict[str, Any]) -> bool:
    path = folder / item["path"]
    if not path.is_file():
        return False
    expected = int(item.get("size") or 0)
    return expected <= 0 or path.stat().st_size == expected


def scan_target(folder: Path, files: list[dict[str, Any]]) -> dict[str, Any]:
    missing, bad = [], []
    present = 0
    for item in files:
        if _local_file_ok(folder, item):
            present += 1
        else:
            path = folder / item["path"]
            if path.exists():
                bad.append(item["path"])
            else:
                missing.append(item["path"])
    return {
        "ok": not missing and not bad,
        "present": present,
        "total": len(files),
        "missing": missing,
        "bad": bad,
    }


def target_ready(target: str) -> bool:
    targets = _active_targets()
    info = targets.get(target)
    if not info:
        return False
    files = _load_manifest(info["key"])
    if files:
        return scan_target(info["path"], files)["ok"]
    path: Path = info["path"]
    return _folder_has_files(path)


def _set_job(job_id: str, run_id: int | None = None, **fields: Any) -> None:
    with _lock:
        job = _jobs.get(job_id)
        if job is None:
            if run_id is not None:
                return
            job = {}
            _jobs[job_id] = job
        if run_id is not None:
            if job.get("run_id") not in (None, run_id):
                return
            job["run_id"] = run_id
        job.update(fields)
        job["updated_at"] = time.time()


def _job_copy(job_id: str) -> dict[str, Any]:
    with _lock:
        return dict(_jobs.get(job_id) or {})


def _public_target(key: str, target: str, info: dict[str, Any], manifest: list[dict[str, Any]] | None) -> dict[str, Any]:
    job_id = _job_id(key, target)
    job = _job_copy(job_id)
    scan = None
    if manifest:
        scan = scan_target(info["path"], manifest)
    exists = _folder_has_files(info["path"])
    ready = bool(scan["ok"]) if scan else exists
    state = job.get("state", "idle")
    pause_event = _pause_events.get(job_id)
    return {
        "target": target,
        "label": info.get("name", target),
        "repo": info.get("repo", ""),
        "size": {
            "download_gb": info.get("download_gb", 0),
            "ram_gb": info.get("ram_gb", 0),
            "vram_gb": info.get("vram_gb", 0),
        },
        "path": str(info["path"]),
        "exists": exists,
        "ready": ready,
        "state": state,
        "message": job.get("message", ""),
        "bytes": job.get("bytes", 0),
        "total": job.get("total", 0),
        "percent": job.get("percent", 0),
        "speed": int(job.get("speed", 0)) if state == "running" else 0,
        "paused": bool(pause_event and pause_event.is_set()),
        "files_done": scan["present"] if scan else 0,
        "files_total": scan["total"] if scan else 0,
        "missing": (len(scan["missing"]) + len(scan["bad"])) if scan else 0,
    }


def list_downloaded() -> list[dict[str, Any]]:
    """List every model folder that exists under models/ (all languages/sizes)."""
    root = config.BASE_DIR / "models"
    result: list[dict[str, Any]] = []
    if not root.is_dir():
        return result
    active_paths = {str(info["path"]) for info in _active_targets().values()}
    for lang_dir in sorted(root.iterdir()):
        if not lang_dir.is_dir():
            continue
        for folder in sorted(lang_dir.iterdir()):
            if not folder.is_dir():
                continue
            total = 0
            files = 0
            try:
                for path in folder.rglob("*"):
                    if path.is_file():
                        try:
                            total += path.stat().st_size
                        except OSError:
                            pass
                        files += 1
            except OSError:
                pass
            result.append(
                {
                    "path": folder.relative_to(root).as_posix(),
                    "folder": folder.name,
                    "language": lang_dir.name,
                    "bytes": total,
                    "size_gb": round(total / (1024 ** 3), 2),
                    "files": files,
                    "active": str(folder) in active_paths,
                }
            )
    return result


def get_status() -> dict[str, Any]:
    settings = settings_store.load_settings()
    targets = _active_targets()
    items = []
    for target, info in targets.items():
        manifest = _load_manifest(info["key"])
        items.append(_public_target(info["key"], target, info, manifest))
    return {
        "mode": (settings.get("models") or {}).get("mode", "local"),
        "language": model_catalog.normalize_language(settings.get("language")),
        "auto_download": bool(settings.get("auto_download")),
        "items": items,
        "downloaded": list_downloaded(),
    }


def _check_control(stop_event: threading.Event, pause_event: threading.Event, job_id: str) -> None:
    if stop_event.is_set():
        raise _Cancelled()
    while pause_event.is_set():
        if stop_event.is_set():
            raise _Cancelled()
        _set_job(job_id, state="paused", message="Paused", speed=0)
        time.sleep(0.3)
    if stop_event.is_set():
        raise _Cancelled()


def _copy_stream(
    response,
    handle,
    set_job,
    stop_event: threading.Event,
    pause_event: threading.Event,
    job_id: str,
    already: int,
    start: int,
    job_total: int,
) -> None:
    written = start
    speed = 0.0
    last_t = time.monotonic()
    window_bytes = 0
    while True:
        _check_control(stop_event, pause_event, job_id)
        chunk = response.read(65536)
        if not chunk:
            break
        handle.write(chunk)
        written += len(chunk)
        window_bytes += len(chunk)
        now = time.monotonic()
        elapsed = now - last_t
        if elapsed >= 0.5:
            if elapsed <= 2.0:
                instant = window_bytes / elapsed
                speed = instant if speed <= 0 else (speed * 0.6 + instant * 0.4)
            window_bytes = 0
            last_t = now
            done = already + written
            percent = int(done * 100 / job_total) if job_total else 0
            set_job(bytes=done, percent=min(percent, 100), speed=int(speed))
        else:
            done = already + written
            percent = int(done * 100 / job_total) if job_total else 0
            set_job(bytes=done, percent=min(percent, 100))


def _download_file(
    url: str,
    dest: Path,
    set_job,
    stop_event: threading.Event,
    pause_event: threading.Event,
    job_id: str,
    already: int,
    job_total: int,
) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    start = part.stat().st_size if part.exists() else 0
    headers = {"User-Agent": "VexarAINewsBot/3.0"}
    if start > 0:
        headers["Range"] = f"bytes={start}-"
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=60) as response, open(part, "ab" if start else "wb") as handle:
        if start and getattr(response, "status", 200) != 206:
            handle.close()
            part.unlink(missing_ok=True)
            start = 0
            with open(part, "wb") as fresh:
                _copy_stream(
                    response, fresh, set_job, stop_event, pause_event, job_id,
                    already, start, job_total,
                )
            part.replace(dest)
            return
        _copy_stream(
            response, handle, set_job, stop_event, pause_event, job_id,
            already, start, job_total,
        )
    part.replace(dest)


def _run(target: str, info: dict[str, Any], job_id: str, run_id: int, pause_event: threading.Event, stop_event: threading.Event) -> None:
    key = info["key"]
    folder: Path = info["path"]
    repo = info["repo"]

    def set_job(**fields: Any) -> None:
        _set_job(job_id, run_id, **fields)

    try:
        set_job(state="preparing", message="Preparing file list", percent=0, bytes=0, total=0, speed=0)
        files = _get_manifest(key, repo)
        folder.mkdir(parents=True, exist_ok=True)

        # Check free space before download.
        needed = sum(
            max(0, int(item.get("size") or 0) - ((folder / item["path"]).stat().st_size if (folder / item["path"]).is_file() else 0))
            for item in files
        )
        free = shutil.disk_usage(str(folder)).free
        if needed > free - MIN_FREE_MB * 1024 * 1024:
            set_job(
                state="error",
                message=(
                    f"Not enough disk space. Need {round(needed / (1024 ** 3), 1)} GB free, "
                    f"but only {round(free / (1024 ** 3), 1)} GB is free. "
                    "Free some space and try again."
                ),
                speed=0,
            )
            return

        total_bytes = sum(int(item.get("size") or 0) for item in files)
        set_job(state="running", message="Downloading", total=total_bytes, bytes=0, percent=0, speed=0)
        completed = 0
        for index, item in enumerate(files, start=1):
            _check_control(stop_event, pause_event, job_id)
            set_job(message=f"Downloading {item['path']} ({index}/{len(files)})")
            if _local_file_ok(folder, item):
                completed += int(item.get("size") or 0)
                set_job(bytes=completed, percent=int(completed * 100 / total_bytes) if total_bytes else 0)
                continue
            dest = folder / item["path"]
            if dest.exists():
                dest.unlink(missing_ok=True)
            url = HF_RESOLVE.format(repo=repo, path=item["path"])
            _download_file(
                url, dest, set_job, stop_event, pause_event, job_id, completed, total_bytes
            )
            completed += int(item.get("size") or 0)
            set_job(bytes=completed, percent=int(completed * 100 / total_bytes) if total_bytes else 0, speed=0)

        # Scan and repair missing or broken files. Only broken files are fetched again.
        set_job(state="verifying", message="Checking downloaded files", speed=0)
        scan = scan_target(folder, files)
        if not scan["ok"]:
            broken = scan["missing"] + scan["bad"]
            set_job(message=f"Repairing {len(broken)} missing or broken file(s)")
            for path in broken:
                _check_control(stop_event, pause_event, job_id)
                item = next((f for f in files if f["path"] == path), None)
                if not item:
                    continue
                dest = folder / path
                dest.unlink(missing_ok=True)
                _download_file(
                    HF_RESOLVE.format(repo=repo, path=path), dest, set_job,
                    stop_event, pause_event, job_id, 0, 0,
                )
            scan = scan_target(folder, files)
        if not scan["ok"]:
            set_job(state="error", message="Some files are still missing after repair.", speed=0)
            return
        _save_manifest(key, repo, files)
        set_job(state="done", message="Ready", percent=100, speed=0)
        logger.info("Model ready: %s -> %s", target, folder)
    except _Cancelled:
        logger.info("Download stopped: %s", target)
    except Exception as exc:
        logger.warning("Download failed for %s: %s", target, exc)
        set_job(state="error", message=str(exc), speed=0)


def start_download(target: str) -> tuple[int, dict[str, Any]]:
    global _run_seq
    targets = _active_targets()
    if target not in targets:
        return 400, {"error": f"Unknown or unused model target: {target}"}
    info = targets[target]
    job_id = _job_id(info["key"], target)
    job = _job_copy(job_id)
    if job.get("state") in ("queued", "preparing", "running", "verifying", "paused"):
        return 409, {"error": "This download is already running."}
    if target_ready(target):
        return 200, {"started": [], "downloads": get_status()}
    with _lock:
        _run_seq += 1
        run_id = _run_seq
        _jobs[job_id] = {
            "run_id": run_id,
            "state": "queued",
            "message": "Starting",
            "bytes": 0,
            "total": 0,
            "percent": 0,
            "speed": 0,
            "updated_at": time.time(),
        }
        pause_event = threading.Event()
        stop_event = threading.Event()
        _pause_events[job_id] = pause_event
        _stop_events[job_id] = stop_event
    thread = threading.Thread(
        target=_run, args=(target, info, job_id, run_id, pause_event, stop_event), daemon=True
    )
    thread.start()
    return 200, {"started": [target], "downloads": get_status()}


def pause_download(target: str) -> tuple[int, dict[str, Any]]:
    targets = _active_targets()
    info = targets.get(target)
    if not info:
        return 400, {"error": f"Unknown or unused model target: {target}"}
    job_id = _job_id(info["key"], target)
    event = _pause_events.get(job_id)
    job = _job_copy(job_id)
    if not event or job.get("state") not in ("queued", "preparing", "running", "verifying", "paused"):
        return 400, {"error": "This download is not running."}
    event.set()
    _set_job(job_id, state="paused", message="Paused", speed=0)
    return 200, {"downloads": get_status()}


def resume_download(target: str) -> tuple[int, dict[str, Any]]:
    targets = _active_targets()
    info = targets.get(target)
    if not info:
        return 400, {"error": f"Unknown or unused model target: {target}"}
    job_id = _job_id(info["key"], target)
    event = _pause_events.get(job_id)
    if not event or not event.is_set():
        return 400, {"error": "This download is not paused."}
    event.clear()
    _set_job(job_id, state="running", message="Resuming")
    return 200, {"downloads": get_status()}


def _stop_job(job_id: str) -> None:
    with _lock:
        stop = _stop_events.pop(job_id, None)
        pause = _pause_events.pop(job_id, None)
        _jobs.pop(job_id, None)
    if pause is not None:
        pause.clear()
    if stop is not None:
        stop.set()


def cancel_all() -> None:
    """Stop and forget all running/paused downloads (used when model choice changes)."""
    with _lock:
        stops = list(_stop_events.values())
        pauses = list(_pause_events.values())
        _stop_events.clear()
        _pause_events.clear()
        _jobs.clear()
    for pause in pauses:
        pause.clear()
    for stop in stops:
        stop.set()


def _remove_dir(folder: Path) -> None:
    if folder.exists():
        shutil.rmtree(folder, ignore_errors=False)


def delete_target(target: str) -> tuple[int, dict[str, Any]]:
    targets = _active_targets()
    info = targets.get(target)
    if not info:
        return 400, {"error": f"Unknown or unused model target: {target}"}
    _stop_job(_job_id(info["key"], target))
    folder: Path = info["path"]
    if not folder.exists():
        return 400, {"error": "This model is not downloaded."}
    try:
        _remove_dir(folder)
    except OSError as exc:
        return 500, {"error": f"Could not delete the model files: {exc}"}
    manifest_path(info["key"]).unlink(missing_ok=True)
    logger.info("Deleted model files: %s", folder)
    return 200, {"deleted": target, "downloads": get_status()}


def delete_downloaded(rel_path: str) -> tuple[int, dict[str, Any]]:
    root = (config.BASE_DIR / "models").resolve()
    rel_path = str(rel_path or "").strip().replace("\\", "/").strip("/")
    if not rel_path or ".." in rel_path.split("/"):
        return 400, {"error": "Invalid model path."}
    folder = (root / rel_path).resolve()
    try:
        folder.relative_to(root)
    except ValueError:
        return 400, {"error": "Invalid model path."}
    if folder == root or not folder.is_dir():
        return 404, {"error": "Model folder not found."}
    # Stop any active download that writes into this folder.
    for target, info in _active_targets().items():
        if str(info["path"]) == str(folder):
            _stop_job(_job_id(info["key"], target))
    try:
        _remove_dir(folder)
    except OSError as exc:
        return 500, {"error": f"Could not delete the model files: {exc}"}
    # Remove an empty language folder and stale manifest entries.
    try:
        if folder.parent != root and folder.parent.is_dir() and not any(folder.parent.iterdir()):
            folder.parent.rmdir()
    except OSError:
        pass
    # Manifests stay cached: they are small and only hold the file list.
    logger.info("Deleted model folder: %s", folder)
    return 200, {"deleted": rel_path, "downloads": get_status()}


def auto_download_missing() -> list[str]:
    settings = settings_store.load_settings()
    if not settings.get("auto_download"):
        return []
    if (settings.get("models") or {}).get("mode") != "local":
        return []
    started = []
    for target in _active_targets():
        if target_ready(target):
            continue
        status, _ = start_download(target)
        if status == 200:
            started.append(target)
    return started

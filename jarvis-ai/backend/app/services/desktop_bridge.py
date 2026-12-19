import base64
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Dict, List, Optional
import httpx
from app.core.config import get_settings
from app.core.emergency import emergency_coordinator

ALLOWED_APPS = {
    "chrome": [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ],
    "edge": [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ],
    "vscode": [
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe"),
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Microsoft VS Code\bin\code.cmd"),
    ],
    "notepad": [r"C:\Windows\System32\notepad.exe"],
    "calculator": [r"C:\Windows\System32\calc.exe"],
    "explorer": [r"C:\Windows\explorer.exe"],
    "terminal": [
        os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WindowsApps\wt.exe"),
        r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe",
    ],
}

SAFE_FOLDER_NAME = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9 _\-]{0,80}$")


def _find_app_binary(app_name: str) -> Optional[str]:
    key = app_name.lower().strip()
    aliases = {
        "visual studio code": "vscode",
        "vs code": "vscode",
        "code": "vscode",
        "google chrome": "chrome",
        "browser": "chrome",
        "microsoft edge": "edge",
        "file explorer": "explorer",
        "calc": "calculator",
        "powershell": "terminal",
        "windows terminal": "terminal",
    }
    key = aliases.get(key, key)
    if key not in ALLOWED_APPS:
        return None
    for candidate in ALLOWED_APPS[key]:
        if os.path.exists(candidate):
            return candidate
    if key == "vscode":
        return shutil.which("code") or shutil.which("code.cmd")
    return shutil.which(key)


def _known_folder(folder_key: str) -> Optional[Path]:
    home = Path.home()
    mapping = {
        "downloads": home / "Downloads",
        "desktop": home / "Desktop",
        "documents": home / "Documents",
        "pictures": home / "Pictures",
        "projects": get_settings().projects_dir,
        "workspace": Path(get_settings().jarvis_default_workspace),
    }
    return mapping.get(folder_key.lower().strip())


def execute_local_desktop_action(action: str, params: dict) -> dict:
    """Strict allowlisted Windows desktop automation (zero arbitrary shell execution)."""
    if emergency_coordinator.emergency_active:
        return {"ok": False, "message": "Emergency stop is active. Reset emergency state before running desktop actions."}

    act = action.lower().strip()
    if act == "open_app":
        app_name = str(params.get("app", ""))
        binary = _find_app_binary(app_name)
        if not binary:
            return {
                "ok": False,
                "message": f"Application '{app_name}' is not in the allowlist or was not found. Allowed: {', '.join(sorted(ALLOWED_APPS.keys()))}.",
            }
        args = [binary]
        url = str(params.get("url", "")).strip()
        if url and url.startswith(("http://", "https://")) and "chrome" in binary.lower() or "msedge" in binary.lower():
            if url:
                args.append(url)
        subprocess.Popen(args, shell=False)
        return {"ok": True, "action": act, "message": f"Opened {app_name}."}

    elif act == "open_url":
        url = str(params.get("url", "")).strip()
        if not url.startswith(("http://", "https://")):
            return {"ok": False, "message": "Only http/https URLs can be opened."}
        chrome = _find_app_binary("chrome") or _find_app_binary("edge")
        if chrome:
            subprocess.Popen([chrome, url], shell=False)
        else:
            import webbrowser
            webbrowser.open(url)
        return {"ok": True, "action": act, "message": f"Opened {url} in browser."}

    elif act == "open_folder":
        target = _known_folder(str(params.get("folder", "")))
        if not target:
            raw_path = str(params.get("path", "")).strip()
            if raw_path:
                cand = Path(raw_path).resolve()
                home = Path.home().resolve()
                proj = get_settings().projects_dir.resolve()
                if home in cand.parents or cand == home or proj in cand.parents or cand == proj:
                    target = cand
        if not target or not target.exists():
            return {"ok": False, "message": "Folder not found or outside permitted user directories."}
        if os.name == "nt":
            os.startfile(str(target))  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["explorer", str(target)], shell=False)
        return {"ok": True, "action": act, "path": str(target), "message": f"Opened folder {target}."}

    elif act == "create_folder":
        location = str(params.get("location", "desktop"))
        name = str(params.get("name", "")).strip()
        if not SAFE_FOLDER_NAME.match(name):
            return {"ok": False, "message": "Invalid folder name. Use letters, numbers, spaces, hyphens, or underscores."}
        base = _known_folder(location)
        if not base:
            return {"ok": False, "message": "Permitted locations: desktop, documents, downloads, projects."}
        dest = (base / name).resolve()
        dest.mkdir(parents=True, exist_ok=True)
        return {"ok": True, "action": act, "path": str(dest), "message": f"Created folder '{name}' in {location} ({dest})."}

    elif act == "open_coding_environment":
        workspace = str(params.get("workspace") or get_settings().jarvis_default_workspace)
        Path(workspace).mkdir(parents=True, exist_ok=True)
        code_bin = _find_app_binary("vscode")
        if not code_bin:
            return {"ok": False, "message": "VS Code was not found on this machine."}
        subprocess.Popen([code_bin, workspace], shell=False)
        return {
            "ok": True,
            "action": act,
            "workspace": workspace,
            "message": "Certainly! Your coding environment is ready. What would you like to build today?",
        }

    elif act == "screenshot":
        try:
            from PIL import ImageGrab
            out = get_settings().screenshots_dir / f"screen_{int(time.time())}.png"
            img = ImageGrab.grab()
            img.thumbnail((1440, 900))
            img.save(out, format="PNG")
            b64 = base64.b64encode(out.read_bytes()).decode("ascii")
            return {"ok": True, "action": act, "path": str(out), "image_base64": b64, "mime_type": "image/png", "message": "Captured screen snapshot."}
        except Exception as exc:
            return {"ok": False, "message": f"Screenshot failed: {exc}. On headless sessions, install the desktop companion app."}

    elif act == "list_system_info":
        import psutil
        mem = psutil.virtual_memory()
        disk = psutil.disk_usage(Path.home().anchor or "C:\\")
        return {
            "ok": True,
            "action": act,
            "cpu_percent": psutil.cpu_percent(interval=0.1),
            "memory_percent": mem.percent,
            "memory_used_gb": round(mem.used / (1024 ** 3), 2),
            "memory_total_gb": round(mem.total / (1024 ** 3), 2),
            "disk_free_gb": round(disk.free / (1024 ** 3), 2),
            "message": "Collected live Windows system telemetry.",
        }

    elif act == "get_clipboard":
        try:
            import tkinter as tk
            root = tk.Tk()
            root.withdraw()
            text = root.clipboard_get()
            root.destroy()
            return {"ok": True, "action": act, "text": text[:5000]}
        except Exception as exc:
            return {"ok": False, "message": f"Could not read clipboard: {exc}"}

    return {"ok": False, "message": f"Unsupported desktop action: {act}"}


async def check_external_desktop_bridge() -> dict:
    s = get_settings()
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            r = await client.get(
                f"{s.jarvis_desktop_bridge_url}/health",
                headers={"X-Jarvis-Desktop-Token": s.jarvis_desktop_token},
            )
            if r.status_code == 200:
                return {"connected": True, "bridge_url": s.jarvis_desktop_bridge_url, "data": r.json()}
    except Exception:
        pass
    return {
        "connected": False,
        "bridge_url": s.jarvis_desktop_bridge_url,
        "mode": "backend_direct_windows_allowlist",
        "message": "Standalone Electron desktop bridge is offline. Backend allowlisted Windows actions remain available when running locally.",
    }

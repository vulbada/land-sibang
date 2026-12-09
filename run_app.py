"""Unified cross-platform launcher for Landscape Spec Auto-Generator.

Supports both windowless background execution (pythonw.exe) and console execution.
- Automatically detects an already-running instance and opens its browser tab instead of duplicating.
- Redirects stdout/stderr to ./data/server.log when running without a console (pythonw.exe).
- Records PID in ./data/server.pid so stop.bat or the UI [서버 종료] button can stop it cleanly.
"""
from __future__ import annotations

import argparse
import ctypes
import importlib.util
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = ROOT_DIR / "backend"
FRONTEND_DIR = ROOT_DIR / "frontend"
DATA_DIR = ROOT_DIR / "data"
LOG_FILE = DATA_DIR / "server.log"
PID_FILE = DATA_DIR / "server.pid"

REQUIRED_MODULES = (
    "fastapi",
    "uvicorn",
    "lxml",
    "docx",
    "pymupdf",
    "pdfplumber",
    "olefile",
    "xlrd",
    "playwright",
    "google.genai",
)

NO_WINDOW_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0


def _is_windowless() -> bool:
    return sys.stdout is None or sys.stderr is None or Path(sys.executable).name.lower() == "pythonw.exe"


def _setup_logging(windowless: bool) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if windowless or sys.stdout is None or sys.stderr is None:
        log_stream = LOG_FILE.open("a", encoding="utf-8", buffering=1)
        sys.stdout = log_stream
        sys.stderr = log_stream
        print(f"\n--- Launched at {time.strftime('%Y-%m-%d %H:%M:%S')} (PID={os.getpid()}) ---", flush=True)
    elif hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def _show_error_dialog(message: str) -> None:
    if os.name == "nt":
        try:
            ctypes.windll.user32.MessageBoxW(0, message, "조경공사 시방서 실행 오류", 0x10)
        except Exception:
            pass


def _compute_local_backend_mtime() -> int:
    app_dir = BACKEND_DIR / "app"
    dist_index = FRONTEND_DIR / "dist" / "index.html"
    try:
        mtimes = [p.stat().st_mtime for p in app_dir.rglob("*.py")]
        if dist_index.exists():
            mtimes.append(dist_index.stat().st_mtime)
        return int(max(mtimes, default=0))
    except Exception:
        return 0


def _detect_running_instance(preferred: int = 8000, scan_count: int = 5) -> tuple[str, dict] | None:
    """Return (url, health_payload) if Landscape Spec Auto-Generator is already running locally."""
    for port in range(preferred, preferred + scan_count):
        url = f"http://127.0.0.1:{port}"
        try:
            with urllib.request.urlopen(f"{url}/api/health", timeout=0.6) as resp:
                if resp.status == 200:
                    payload = json.loads(resp.read().decode("utf-8", errors="ignore"))
                    if payload.get("app") == "Landscape Spec Auto-Generator":
                        return url, payload
        except Exception:
            continue
    return None


def _shutdown_running_instance(url: str) -> None:
    """Ask a stale local instance to shut down and wait briefly until its port is released."""
    try:
        req = urllib.request.Request(f"{url}/api/system/shutdown", method="POST")
        with urllib.request.urlopen(req, timeout=2.0):
            pass
    except Exception:
        return
    for _ in range(25):
        time.sleep(0.2)
        try:
            with urllib.request.urlopen(f"{url}/api/health", timeout=0.4):
                continue
        except Exception:
            return


def find_free_port(preferred: int = 8000, max_tries: int = 20) -> int:
    for port in range(preferred, preferred + max_tries):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise RuntimeError(f"포트 {preferred}~{preferred + max_tries - 1}가 모두 사용 중입니다.")


def ensure_workspace_dirs() -> None:
    """Create only internal app runtime folders (never auto-create user document folders)."""
    for name in ("templates", "output", "data"):
        (ROOT_DIR / name).mkdir(parents=True, exist_ok=True)


def ensure_python_deps(windowless: bool) -> None:
    missing = [m for m in REQUIRED_MODULES if importlib.util.find_spec(m) is None]
    if missing:
        print(f"[1/3] 누락된 Python 패키지 설치 중: {', '.join(missing)}", flush=True)
        subprocess.check_call(
            [sys.executable, "-m", "pip", "install", "-r", str(BACKEND_DIR / "requirements.txt")],
            creationflags=NO_WINDOW_FLAGS if windowless else 0,
        )
    else:
        print("[1/3] 백엔드 Python 의존성 확인 완료", flush=True)


def ensure_frontend_build(windowless: bool) -> None:
    npm_exe = "npm.cmd" if os.name == "nt" else "npm"
    flags = NO_WINDOW_FLAGS if windowless else 0
    if not (FRONTEND_DIR / "node_modules").exists():
        print("[2/3] 프론트엔드 패키지 설치 중...", flush=True)
        subprocess.check_call(
            [npm_exe, "install", "--prefix", str(FRONTEND_DIR), "--legacy-peer-deps"],
            creationflags=flags,
        )
    if not (FRONTEND_DIR / "dist" / "index.html").exists():
        print("[2/3] 프론트엔드 프로덕션 빌드 중...", flush=True)
        subprocess.check_call(
            [npm_exe, "run", "build", "--prefix", str(FRONTEND_DIR)],
            creationflags=flags,
        )
    else:
        print("[2/3] 프론트엔드 빌드 확인 완료", flush=True)


def open_browser_when_ready(url: str) -> None:
    health_url = f"{url}/api/health"
    for _ in range(80):
        try:
            with urllib.request.urlopen(health_url, timeout=1.5) as resp:
                if resp.status == 200:
                    target = f"{url}/?v={int(time.time())}"
                    print(f"[안내] 브라우저를 엽니다: {target}", flush=True)
                    webbrowser.open(target)
                    return
        except Exception:
            time.sleep(0.35)


def main() -> int:
    parser = argparse.ArgumentParser(description="Landscape Spec Auto-Generator Launcher")
    parser.add_argument("--port", type=int, default=8000, help="Preferred port (default: 8000)")
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open web browser")
    parser.add_argument("--allow-duplicate", action="store_true", help="Start even if already running on default port")
    args = parser.parse_args()

    windowless = _is_windowless()
    _setup_logging(windowless)

    try:
        # If already running on preferred port (standard double-click), reuse only if backend code is up-to-date
        if not args.allow_duplicate and args.port == 8000:
            detected = _detect_running_instance(preferred=8000, scan_count=5)
            if detected:
                existing_url, payload = detected
                local_mtime = _compute_local_backend_mtime()
                running_mtime = payload.get("code_mtime")
                if running_mtime is not None and int(running_mtime) >= local_mtime:
                    print(f"[안내] 이미 실행 중인 최신 서버를 감지했습니다: {existing_url}", flush=True)
                    if not args.no_browser:
                        webbrowser.open(f"{existing_url}/?v={int(time.time())}")
                        time.sleep(0.4)
                    return 0
                print(
                    f"[안내] 구버전 서버({existing_url})를 감지했습니다. 최신 코드로 자동 재기동합니다...",
                    flush=True,
                )
                _shutdown_running_instance(existing_url)

        print("============================================================", flush=True)
        print("  조경공사 시방서 자동 작성 프로그램 (Landscape Spec Auto-Generator)", flush=True)
        print("  KCS 34 00 00 · OWPML HWPX 1급 지원", flush=True)
        print("============================================================", flush=True)

        ensure_workspace_dirs()
        ensure_python_deps(windowless)
        ensure_frontend_build(windowless)

        port = find_free_port(args.port)
        url = f"http://127.0.0.1:{port}"
        print(f"[3/3] 서버 시작 중: {url}", flush=True)

        PID_FILE.write_text(json.dumps({"pid": os.getpid(), "port": port, "url": url}), encoding="utf-8")

        sys.path.insert(0, str(BACKEND_DIR))
        os.environ["PYTHONPATH"] = str(BACKEND_DIR)

        if not args.no_browser:
            t = threading.Thread(target=open_browser_when_ready, args=(url,), daemon=True)
            t.start()

        import uvicorn

        uvicorn.run(
            "app.main:app",
            host="127.0.0.1",
            port=port,
            log_level="info",
            use_colors=not windowless,
        )
        return 0
    except Exception as exc:
        print(f"[ERROR] {exc}", flush=True)
        if windowless:
            _show_error_dialog(f"프로그램 실행 중 오류가 발생했습니다:\n{exc}\n\n로그 파일: {LOG_FILE}")
        return 1
    finally:
        try:
            if PID_FILE.exists():
                info = json.loads(PID_FILE.read_text(encoding="utf-8"))
                if info.get("pid") == os.getpid():
                    PID_FILE.unlink(missing_ok=True)
        except Exception:
            pass


if __name__ == "__main__":
    raise SystemExit(main())

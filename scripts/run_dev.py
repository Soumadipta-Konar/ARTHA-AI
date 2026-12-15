"""Cross-platform one-command local development launcher for ARTHA AI."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT_DIR = Path(__file__).resolve().parents[1]


def _resolve_python() -> str:
    win_venv = ROOT_DIR / ".venv" / "Scripts" / "python.exe"
    posix_venv = ROOT_DIR / ".venv" / "bin" / "python"
    if win_venv.exists():
        return str(win_venv)
    if posix_venv.exists():
        return str(posix_venv)
    return sys.executable


def main() -> int:
    python_exe = _resolve_python()
    npm_exe = shutil.which("npm")
    if npm_exe is None:
        print("Error: npm executable not found on PATH.", file=sys.stderr)
        return 1

    print("[ARTHA AI] Bootstrapping local database, RL policy, and Hybrid RAG index...")
    subprocess.run([python_exe, str(ROOT_DIR / "scripts" / "bootstrap_demo.py")], check=True, cwd=ROOT_DIR)

    backend_env = os.environ.copy()
    backend_env.setdefault("PREWARM_RAG_MODELS", "true")

    print("[ARTHA AI] Starting FastAPI backend on http://127.0.0.1:8000 ...")
    backend_proc = subprocess.Popen(
        [
            python_exe,
            "-m",
            "uvicorn",
            "app.main:app",
            "--app-dir",
            "backend",
            "--host",
            "127.0.0.1",
            "--port",
            "8000",
        ],
        cwd=ROOT_DIR,
        env=backend_env,
    )

    print("[ARTHA AI] Starting Vite frontend on http://localhost:5173 ...")
    frontend_proc = subprocess.Popen(
        [npm_exe, "--prefix", "frontend", "run", "dev"],
        cwd=ROOT_DIR,
    )

    try:
        while True:
            if backend_proc.poll() is not None:
                print("[ARTHA AI] Backend process exited.", file=sys.stderr)
                return backend_proc.returncode or 1
            if frontend_proc.poll() is not None:
                print("[ARTHA AI] Frontend process exited.", file=sys.stderr)
                return frontend_proc.returncode or 1
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\n[ARTHA AI] Shutting down servers...")
    finally:
        for proc in (frontend_proc, backend_proc):
            if proc.poll() is None:
                proc.terminate()
        for proc in (frontend_proc, backend_proc):
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

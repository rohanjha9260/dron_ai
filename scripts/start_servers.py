"""Dron-AI Server Launcher.

Runs both the FastAPI backend (port 8000) and the Next.js frontend (port 3000)
concurrently, and opens the web UI in the default browser.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
FRONTEND_DIR = REPO_ROOT / "frontend"


def _shutdown_processes(processes: list[subprocess.Popen[bytes]]) -> None:
    for proc in reversed(processes):
        if proc.poll() is None:
            proc.terminate()
    for proc in reversed(processes):
        if proc.poll() is None:
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


def main() -> None:
    print("\n==============================================================")
    print("         Launching Dron-AI Career Guidance Platform           ")
    print("==============================================================")

    started: list[subprocess.Popen[bytes]] = []
    try:
        # 1. Start FastAPI Backend API on port 8000
        print("[1/2] Starting FastAPI Backend API on http://localhost:8000 ...")
        backend = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--reload", "--port", "8000"],
            cwd=str(BACKEND_DIR),
        )
        started.append(backend)

        # 2. Start Next.js Frontend on port 3000
        print("[2/2] Starting Next.js Frontend on http://localhost:3000 ...")
        npm_cmd = "npm.cmd" if os.name == "nt" else "npm"
        frontend = subprocess.Popen(
            [npm_cmd, "run", "dev"],
            cwd=str(FRONTEND_DIR),
        )
        started.append(frontend)

        time.sleep(2.5)

        print("\n==============================================================")
        print("                Both Servers Are Starting!                    ")
        print("==============================================================")
        print("   Frontend UI:  http://localhost:3000")
        print("   Dashboard:    http://localhost:3000/dashboard")
        print("   Backend API:  http://localhost:8000/api/v1/health")
        print("==============================================================")
        print("   Press Ctrl+C in this terminal anytime to stop both servers.\n")

        try:
            webbrowser.open("http://localhost:3000")
        except webbrowser.Error as exc:
            print(f"Could not auto-open browser: {exc}")

        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nStopping servers gracefully...")
    finally:
        _shutdown_processes(started)
        if started:
            print("All servers stopped successfully.")


if __name__ == "__main__":
    main()

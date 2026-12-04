"""Cross-platform helper for `make test`, `make demo-up`, and `make demo-reset`."""

from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ERP_DIR = ROOT / "apps" / "erp-demo"


def wait_for_health(url: str, timeout_s: float = 15.0) -> bool:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1.5) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(0.3)
    return False


def cmd_test() -> int:
    return subprocess.call(
        [
            sys.executable,
            "-m",
            "pytest",
            "-v",
            "tests/test_contracts.py",
            "tests/test_firestore_schema.py",
            "tests/test_gateway_health.py",
        ],
        cwd=ROOT,
    )


def cmd_reset() -> int:
    if os.getenv("BOLO_ALLOW_DEMO_DATA") != "1":
        print("Demo reset is disabled. Real ERP records are never reseeded.")
        return 1
    t0 = time.time()
    rc = subprocess.call(["node", "src/seed.js"], cwd=ERP_DIR)
    elapsed = time.time() - t0
    if rc == 0:
        print(f"ERP seed data reset in {elapsed:.2f}s")
    return rc


def cmd_up(check_only: bool = False) -> int:
    env = os.environ.copy()
    gateway_port = env.get("GATEWAY_PORT", "8000")
    erp_port = env.get("ERP_PORT", "3001")

    gw_proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "gateway.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            gateway_port,
        ],
        cwd=ROOT,
        env=env,
    )
    erp_proc = None
    if env.get("BOLO_ALLOW_DEMO_DATA") == "1":
        erp_proc = subprocess.Popen(
            ["node", "src/server.js"],
            cwd=ERP_DIR,
            env={**env, "PORT": erp_port},
        )


    try:
        gw_ok = wait_for_health(f"http://127.0.0.1:{gateway_port}/healthz")
        erp_ok = wait_for_health(f"http://127.0.0.1:{erp_port}/healthz") if erp_proc else True
        print(f"Gateway http://127.0.0.1:{gateway_port}/healthz -> {'200 OK' if gw_ok else 'FAILED'}")
        print(f"Bolo ERP: http://127.0.0.1:{gateway_port}/erp (real records; no seeded data)" if not erp_proc else f"Explicit fixture ERP port {erp_port}: {'OK' if erp_ok else 'FAILED'}")
        if not (gw_ok and erp_ok):
            return 1
        if check_only:
            return 0
        print("Services running. Press Ctrl+C to stop.")
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        return 0
    finally:
        for proc in (gw_proc, erp_proc):
            if proc is not None and proc.poll() is None:
                if os.name == "nt":
                    proc.terminate()
                else:
                    proc.send_signal(signal.SIGTERM)
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()


def main() -> int:
    parser = argparse.ArgumentParser(description="Bolo demo runner")
    parser.add_argument("action", choices=["test", "up", "reset"])
    parser.add_argument("--check", action="store_true", help="Verify health checks and exit")
    args = parser.parse_args()

    if args.action == "test":
        return cmd_test()
    if args.action == "reset":
        return cmd_reset()
    return cmd_up(check_only=args.check)


if __name__ == "__main__":
    raise SystemExit(main())

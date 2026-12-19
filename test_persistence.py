#!/usr/bin/env python3
"""
Automated Verification Script for Cloud-Based Inventory Management
Verifies:
  1. Initial seeding of 10 products (PRD-001 through PRD-010)
  2. Stock addition (+5 on PRD-001: 25 -> 30)
  3. Negative stock rejection (400 Bad Request)
  4. Stock removal triggering low-stock alert (-25 on PRD-001: 30 -> 5 <= 10)
  5. Threshold update triggering low-stock alert (PRD-002 threshold -> 20)
  6. SQLite persistence across full server restart
"""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

BASE_DIR = Path(__file__).resolve().parent
APP_PATH = BASE_DIR / "app.py"
TEST_PORT = 5055
BASE_URL = f"http://127.0.0.1:{TEST_PORT}"


def api_get(path: str) -> dict:
    with urllib.request.urlopen(f"{BASE_URL}{path}", timeout=5) as resp:
        return json.loads(resp.read().decode("utf-8"))


def api_post(path: str, payload: dict) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{BASE_URL}{path}",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=5) as resp:
        return json.loads(resp.read().decode("utf-8"))


def wait_for_server(timeout: float = 10.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            health = api_get("/api/health")
            if health.get("status") == "ok":
                return
        except Exception:
            time.sleep(0.15)
    raise RuntimeError("Server did not start within timeout.")


def start_server(db_path: Path) -> subprocess.Popen:
    env = os.environ.copy()
    env["HOST"] = "127.0.0.1"
    env["PORT"] = str(TEST_PORT)
    env["INVENTORY_DB_PATH"] = str(db_path)
    proc = subprocess.Popen(
        [sys.executable, str(APP_PATH)],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    wait_for_server()
    return proc


def stop_server(proc: subprocess.Popen) -> None:
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)


def run_tests() -> None:
    with tempfile.TemporaryDirectory(prefix="inventory_test_") as tmp_dir:
        db_path = Path(tmp_dir) / "inventory.db"

        print("Starting Phase 1: Initial seed, stock mutations, and threshold updates...")
        proc = start_server(db_path)
        try:
            initial = api_get("/api/products")
            assert len(initial["products"]) == 10, f"Expected 10 seeded products, got {len(initial['products'])}"
            assert initial["summary"]["total_units"] == 187, f"Expected 187 units, got {initial['summary']['total_units']}"
            assert initial["summary"]["low_stock_count"] == 0, "Expected 0 initial low-stock alerts"

            # Phase 1: Add 5 units (25 -> 30), then remove 25 units (30 -> 5 <= threshold 10)
            res = api_post("/api/products/PRD-001/stock", {"operation": "add", "amount": 5})
            assert res["product"]["quantity"] == 30

            # Verify negative stock is rejected
            try:
                api_post("/api/products/PRD-001/stock", {"operation": "remove", "amount": 999})
                raise AssertionError("Expected HTTP 400 when removing more than available stock")
            except urllib.error.HTTPError as err:
                assert err.code == 400, f"Expected 400 Bad Request, got {err.code}"

            res = api_post("/api/products/PRD-001/stock", {"operation": "remove", "amount": 25})
            assert res["product"]["quantity"] == 5 and res["product"]["low_stock"] is True

            # Update threshold on PRD-002 to 20 (qty 18 <= 20 -> low_stock=True)
            res = api_post("/api/products/PRD-002/threshold", {"min_threshold": 20})
            assert res["product"]["min_threshold"] == 20 and res["product"]["low_stock"] is True
        finally:
            stop_server(proc)

        print("Starting Phase 2: Restarting app.py and verifying SQLite persistence...")
        proc = start_server(db_path)
        try:
            # Phase 2: Terminate server, restart app.py, and verify retained records
            after = api_get("/api/products")
            by_id = {p["id"]: p for p in after["products"]}
            assert by_id["PRD-001"]["quantity"] == 5 and by_id["PRD-001"]["low_stock"] is True
            assert by_id["PRD-002"]["min_threshold"] == 20 and by_id["PRD-002"]["low_stock"] is True
            assert len(after["recent_logs"]) >= 3, "Expected persisted audit logs"
        finally:
            stop_server(proc)

    print("ALL PERSISTENCE AND FUNCTIONAL TESTS PASSED!")


if __name__ == "__main__":
    run_tests()

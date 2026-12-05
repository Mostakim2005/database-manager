#!/usr/bin/env python3
"""Database Manager health & GitHub domain diagnostics doctor (Python 3 stdlib only)."""

from __future__ import annotations

import argparse
import datetime
import json
import pathlib
import subprocess
import sys
import urllib.request
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parent.parent


def run_cmd(cmd: list[str]) -> tuple[int, str, str]:
    proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, check=False)
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def probe_portal(url: str = "http://127.0.0.1:8770/health", timeout: float = 1.5) -> tuple[bool, str]:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return (200 <= resp.status < 300, f"HTTP {resp.status}")
    except Exception:
        return (False, "offline (start with start-server.bat)")


def run_doctor(smoke: bool = False) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []

    # 1. Validate repo hygiene & doc anchors
    rc, out, err = run_cmd([sys.executable, "scripts/validate-repo.py"])
    checks.append({
        "stage": "validate_repo",
        "status": "pass" if rc == 0 else "fail",
        "detail": (out.splitlines()[-1] if out else err.splitlines()[0] if err else f"rc={rc}"),
    })

    # 2. Verify SQLite compilation
    rc, out, err = run_cmd([sys.executable, "src/db_export.py", "--verify"])
    checks.append({
        "stage": "sqlite_verify",
        "status": "pass" if rc == 0 else "fail",
        "detail": (out.splitlines()[-1] if out else err.splitlines()[0] if err else f"rc={rc}"),
    })

    # 3. Verify GitHub domain cache & triage metrics
    rc, out, err = run_cmd([sys.executable, "src/github/cli.py", "--verify", "--json"])
    gh_info = json.loads(out) if (rc == 0 and out.startswith("{")) else {}
    checks.append({
        "stage": "github_domain",
        "status": "pass" if (rc == 0 and gh_info.get("healthy")) else "fail",
        "detail": (
            f"repos={gh_info.get('total_repos')} passing={gh_info.get('passing_ci')} "
            f"failing={gh_info.get('failing_ci')} refreshed={gh_info.get('last_refreshed_at')}"
            if gh_info else (err or f"rc={rc}")
        ),
    })

    # 4. Local portal :8770 health (warn only if stopped)
    up, detail = probe_portal()
    checks.append({
        "stage": "portal_8770",
        "status": "pass" if up else "warn",
        "detail": detail,
    })

    # 5. Optional full unit test smoke run
    if smoke:
        rc, out, err = run_cmd([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-q"])
        tail = (err or out).splitlines()
        checks.append({
            "stage": "unit_tests",
            "status": "pass" if rc == 0 else "fail",
            "detail": tail[-1] if tail else f"rc={rc}",
        })

    any_fail = any(c["status"] == "fail" for c in checks)
    any_warn = any(c["status"] == "warn" for c in checks)
    overall = "fail" if any_fail else ("degraded" if any_warn else "ok")
    return {
        "status": overall,
        "timestamp": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "checks": checks,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Database Manager health & GitHub domain doctor.")
    parser.add_argument("--json", action="store_true", help="Emit deterministic JSON output")
    parser.add_argument("--smoke", action="store_true", help="Include full unittest suite")
    args = parser.parse_args()

    res = run_doctor(smoke=args.smoke)
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"Database Manager Doctor: {res['status'].upper()}")
        for c in res["checks"]:
            print(f"  [{c['status'].upper():4}] {c['stage']:15} {c['detail']}")
    return 1 if res["status"] == "fail" else 0


if __name__ == "__main__":
    raise SystemExit(main())

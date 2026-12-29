#!/usr/bin/env python3
"""Replay each milestone checkpoint against the reference solution."""

import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]


def main():
    dag = json.loads((ROOT / "milestones/DAG.json").read_text(encoding="utf-8"))
    report = {"milestones": [], "all_passed": True}
    with tempfile.TemporaryDirectory() as tmp:
        work = pathlib.Path(tmp) / "replay"
        shutil.copytree(ROOT, work, ignore=shutil.ignore_patterns(
            ".git", "__pycache__", "*.pyc"))
        subprocess.run(["patch", "-p1", "--silent", "-i", "solution/reference.patch"],
                       cwd=work, check=True)
        for node in dag["milestones"]:
            checkpoint = json.loads(
                (ROOT / node["checkpoint_dir"] / "checkpoint.json").read_text(encoding="utf-8"))
            modules = checkpoint["test_modules"]
            run = subprocess.run(
                [sys.executable, "-m", "unittest", "-v"] +
                [f"tests.{name}" if False else name for name in modules],
                cwd=work / "tests", capture_output=True, text=True,
                env={"PATH": "/usr/bin:/bin", "PYTHONHASHSEED": "0", "PYTHONDONTWRITEBYTECODE": "1",
                     "PYTHONPATH": str(work / "tests")})
            ran = [line for line in run.stderr.splitlines() if line.startswith("Ran ")]
            passed = run.returncode == 0
            report["all_passed"] = report["all_passed"] and passed
            report["milestones"].append({
                "milestone_id": node["id"],
                "title": node["title"],
                "depends_on": node["depends_on"],
                "criteria": checkpoint["criteria"],
                "test_modules": modules,
                "result": ran[0].split(" in ")[0] if ran else "no tests ran",
                "passed": passed,
            })
            print(f"{node['id']} {node['title']}: {'passed' if passed else 'FAILED'}")
    out = ROOT / "eval_logs/milestones_report.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return 0 if report["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

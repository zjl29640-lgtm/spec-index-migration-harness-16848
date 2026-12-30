#!/usr/bin/env python3
"""Replay each milestone checkpoint against the reference solution."""

import argparse
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default=None)
    args = parser.parse_args(argv)
    dag = json.loads((ROOT / "milestones/DAG.json").read_text(encoding="utf-8"))
    report = {"milestones": [], "all_passed": True}
    env = dict(os.environ)
    env.update({"PYTHONHASHSEED": "0", "PYTHONDONTWRITEBYTECODE": "1"})
    for key in ("PGHOST", "REDIS_HOST", "REQUIRE_LIVE_INFRA"):
        env.pop(key, None)
    with tempfile.TemporaryDirectory() as tmp:
        work = pathlib.Path(tmp) / "replay"
        shutil.copytree(ROOT, work, ignore=shutil.ignore_patterns(
            ".git", "__pycache__", "*.pyc"))
        subprocess.run(["patch", "-p1", "--silent", "-i",
                        "solution/reference.patch"], cwd=work, check=True)
        for node in dag["milestones"]:
            checkpoint = json.loads(
                (ROOT / node["checkpoint_dir"] / "checkpoint.json")
                .read_text(encoding="utf-8"))
            modules = checkpoint["test_modules"]
            run_env = dict(env)
            run_env["PYTHONPATH"] = str(work / "app") + os.pathsep + str(work / "tests")
            run = subprocess.run(
                [sys.executable, "-B", "-m", "unittest", "-v"] + modules,
                cwd=work, capture_output=True, text=True, env=run_env)
            ran = [line for line in run.stderr.splitlines()
                   if line.startswith("Ran ")]
            passed = run.returncode == 0
            report["all_passed"] = report["all_passed"] and passed
            report["milestones"].append({
                "milestone_id": node["id"],
                "title": node["title"],
                "depends_on": node["depends_on"],
                "checkpoint_dir": node["checkpoint_dir"],
                "criteria": checkpoint["criteria"],
                "test_modules": modules,
                "result": ran[0].split(" in ")[0] if ran else "no tests ran",
                "passed": passed,
            })
            print("%s %s: %s" % (node["id"], node["title"],
                                 "passed" if passed else "FAILED"))
    out_dir = pathlib.Path(args.out_dir) if args.out_dir else ROOT / "eval_logs"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "milestones_report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return 0 if report["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

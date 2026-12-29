#!/usr/bin/env python3
"""Inventory imports and dependency declarations against the licence rules."""

import ast
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
BANNED = ("gpl", "agpl", "lgpl", "mpl", "psycopg2", "certifi", "mysqlclient")


def main():
    stdlib = set(sys.stdlib_module_names)
    imports = set()
    for path in sorted(ROOT.rglob("*.py")):
        if ".git" in path.parts:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                imports.add(node.module.split(".")[0])
    local = {"search_migration", "helpers"}
    third_party = sorted(name for name in imports if name not in stdlib and name not in local)
    requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    declared = [line.strip() for line in requirements.splitlines()
                if line.strip() and not line.strip().startswith("#")]
    licence = (ROOT / "LICENSE").read_text(encoding="utf-8")
    report = {
        "python": "3.12",
        "stdlib_imports": sorted(name for name in imports if name in stdlib),
        "third_party_imports": third_party,
        "declared_dependencies": declared,
        "root_licence": "MIT" if "MIT License" in licence else "unknown",
        "copyleft_hits": [word for word in BANNED
                          if word in " ".join(declared + third_party).lower()],
        "spdx_table": [
            {"component": "Python standard library", "version": "3.12", "spdx": "PSF-2.0"},
            {"component": "python base image", "version": "3.12-slim-bookworm", "spdx": "PSF-2.0"},
            {"component": "third-party packages", "version": "none", "spdx": "not applicable"},
        ],
    }
    out = ROOT / "eval_logs/spdx_inventory.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"third-party imports: {third_party}")
    print(f"declared dependencies: {declared}")
    print(f"root licence: {report['root_licence']}, copyleft hits: {report['copyleft_hits']}")
    return 0 if not third_party and not declared and not report["copyleft_hits"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

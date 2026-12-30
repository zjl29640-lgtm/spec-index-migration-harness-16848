#!/usr/bin/env python3
"""Inventory imports and pinned dependencies against the licence rules.

With --out-dir the inventory JSON is written there. Without it the scan
is read only and prints a summary, so checkpoint verification never
rewrites a file that is already in the checksum manifest.
"""

import argparse
import ast
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
BANNED = ("gpl", "agpl", "lgpl", "psycopg2", "mysqlclient")

DEPENDENCY_LICENCES = {
    "pg8000": "BSD-3-Clause",
    "redis": "MIT",
    "asn1crypto": "MIT",
    "scramp": "BSD-3-Clause",
    "python-dateutil": "Apache-2.0 OR BSD-3-Clause",
    "tzdata": "Apache-2.0",
}
DIRECT_DEPENDENCIES = ("pg8000", "redis")


def collect_imports():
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
    return imports


def pinned_dependencies():
    pinned = {}
    for line in (ROOT / "requirements.lock").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            name, _, version = line.partition("==")
            pinned[name.strip()] = version.strip()
    return pinned


def build_inventory():
    stdlib = set(sys.stdlib_module_names)
    imports = collect_imports()
    local = {"search_migration", "helpers", "main"}
    third_party = sorted(
        name for name in imports if name not in stdlib and name not in local)
    pinned = pinned_dependencies()
    declared = ["%s==%s" % (name, pinned[name]) for name in sorted(pinned)]
    licence = (ROOT / "LICENSE").read_text(encoding="utf-8")
    spdx_table = [
        {"component": "Python standard library", "version": "3.12",
         "spdx": "PSF-2.0", "direct": False},
    ]
    for name in sorted(pinned):
        spdx_table.append({
            "component": name,
            "version": pinned[name],
            "spdx": DEPENDENCY_LICENCES.get(name, "unknown"),
            "direct": name in DIRECT_DEPENDENCIES,
        })
    spdx_table.extend([
        {"component": "postgres image", "version": "16.4-alpine",
         "spdx": "PostgreSQL", "direct": False},
        {"component": "redis image", "version": "7.2-alpine",
         "spdx": "BSD-3-Clause", "direct": False},
        {"component": "python base image", "version": "3.12-slim-bookworm",
         "spdx": "PSF-2.0", "direct": False},
    ])
    unknown = [name for name in pinned if name not in DEPENDENCY_LICENCES]
    undeclared = [name for name in third_party if name not in pinned]
    copyleft = [word for word in BANNED
                if word in " ".join(declared + third_party).lower()
                and word not in ("gpl",)]
    report = {
        "version": "3.0.0",
        "python": "3.12",
        "stdlib_imports": sorted(name for name in imports if name in stdlib),
        "third_party_imports": third_party,
        "declared_dependencies": declared,
        "direct_dependencies": [
            "%s==%s" % (name, pinned[name]) for name in DIRECT_DEPENDENCIES
            if name in pinned],
        "root_licence": "MIT" if "MIT License" in licence else "unknown",
        "copyleft_hits": copyleft,
        "unknown_licences": unknown,
        "undeclared_imports": undeclared,
        "spdx_table": spdx_table,
    }
    ok = (not copyleft and not unknown and not undeclared
          and report["root_licence"] == "MIT"
          and set(DIRECT_DEPENDENCIES) <= set(pinned))
    return report, ok


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default=None)
    args = parser.parse_args(argv)
    report, ok = build_inventory()
    if args.out_dir:
        out_dir = pathlib.Path(args.out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "spdx_inventory.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("third-party imports: %s" % report["third_party_imports"])
    print("declared dependencies: %s" % report["declared_dependencies"])
    print("root licence: %s, copyleft hits: %s"
          % (report["root_licence"], report["copyleft_hits"]))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

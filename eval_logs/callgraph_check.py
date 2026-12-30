#!/usr/bin/env python3
"""Static reachability, size and duplication audit for app sources."""

import ast
import collections
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = ROOT / "app"


def module_name(path):
    relative = path.relative_to(APP)
    parts = list(relative.parts)
    parts[-1] = parts[-1][:-3]
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def imported_modules(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = set()
    package = module_name(path).rsplit(".", 1)[0] if "." in module_name(path) else ""
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                names.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package
                for _ in range(node.level - 1):
                    base = base.rsplit(".", 1)[0] if "." in base else ""
                target = base + ("." + node.module if node.module else "")
                names.add(target.strip("."))
                for alias in node.names:
                    names.add((target + "." + alias.name).strip("."))
            elif node.module:
                names.add(node.module)
                for alias in node.names:
                    names.add(node.module + "." + alias.name)
    return names


def main():
    sources = sorted(APP.rglob("*.py"))
    by_module = {module_name(path): path for path in sources}
    graph = {}
    for path in sources:
        reached = set()
        for name in imported_modules(path):
            candidate = name
            while candidate:
                if candidate in by_module:
                    reached.add(candidate)
                    break
                candidate = candidate.rsplit(".", 1)[0] if "." in candidate else ""
        graph[module_name(path)] = reached
    entry = "main"
    seen = set()
    stack = [entry]
    while stack:
        current = stack.pop()
        if current in seen:
            continue
        seen.add(current)
        stack.extend(graph.get(current, ()))
    business = {name for name in by_module if name != "search_migration.__main__"}
    orphans = sorted(business - seen)
    total_bytes = sum(path.stat().st_size for path in sources)
    lines = []
    for path in sources:
        for line in path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if stripped and not stripped.startswith("#"):
                lines.append(stripped)
    counts = collections.Counter(lines)
    duplicate_lines = sum(count - 1 for count in counts.values() if count > 1)
    duplicate_rate = round(duplicate_lines / len(lines), 6) if lines else 0.0
    hashes = {}
    duplicate_files = []
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or ".git" in path.parts:
            continue
        if path.name in ("SHA256SUMS",) or "__pycache__" in path.parts:
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest in hashes:
            duplicate_files.append([str(hashes[digest].relative_to(ROOT)),
                                    str(path.relative_to(ROOT))])
        hashes[digest] = path
    report = {
        "src_files": len(sources),
        "src_bytes": total_bytes,
        "orphan_modules": orphans,
        "duplicate_line_rate": duplicate_rate,
        "duplicate_files": duplicate_files,
    }
    print(json.dumps(report, indent=2, sort_keys=True))
    ok = (len(sources) >= 14 and total_bytes >= 55 * 1024 and not orphans
          and duplicate_rate <= 0.20 and not duplicate_files)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

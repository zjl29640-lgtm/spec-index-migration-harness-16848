#!/usr/bin/env python3
"""Semantic mutants of the reference modules, each run against the suite.

Every mutant is a single anchored edit applied on top of the reference
patch in a throwaway copy. A mutant counts as killed when the offline
suite fails. Bytecode writing is disabled so no stale cache can mask
an edit, and the live tests skip themselves without infrastructure.
"""

import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
PKG = "app/search_migration"

MUTANTS = [
    ("stem_ing_threshold", "textnorm.py",
     'if len(token) > 5 and token.endswith("ing"):',
     'if len(token) > 9 and token.endswith("ing"):'),
    ("stem_ed_threshold", "textnorm.py",
     'if len(token) > 4 and token.endswith("ed"):',
     'if len(token) > 8 and token.endswith("ed"):'),
    ("stem_es_threshold", "textnorm.py",
     'if len(token) > 4 and token.endswith("es"):',
     'if len(token) > 8 and token.endswith("es"):'),
    ("stem_s_guard", "textnorm.py",
     'if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):',
     'if len(token) > 3 and token.endswith("s"):'),
    ("canonical_lowercase", "textnorm.py",
     "folded = fold_text(raw).strip().lower()",
     "folded = fold_text(raw).strip()"),
    ("canonical_separators", "textnorm.py",
     'hyphenated = SEPARATOR_RE.sub("-", folded)',
     "hyphenated = folded"),
    ("stopwords_ignored", "textnorm.py",
     "return [stem(tok) for tok in raw_tokens if tok not in blocked]",
     "return [stem(tok) for tok in raw_tokens]"),
    ("accent_folding_off", "textnorm.py",
     'decomposed = unicodedata.normalize("NFKD", str(text))',
     "decomposed = str(text)"),
    ("deleted_rows_kept", "documents.py",
     'if row.get("deleted"):',
     'if False and row.get("deleted"):'),
    ("malformed_rows_kept", "documents.py",
     "if not doc_id or (not title.strip() and not body.strip()):",
     "if not doc_id and False:"),
    ("dedupe_oldest_wins", "documents.py",
     "if rank <= winners[doc_id][0]:",
     "if rank >= winners[doc_id][0]:"),
    ("duplicate_not_counted", "documents.py",
     'dropped["duplicate"] += 1',
     'dropped["duplicate"] += 0'),
    ("popularity_not_clamped", "documents.py",
     "clamped = max(0.0, number)",
     "clamped = number"),
    ("synonym_weight_full", "synonyms.py",
     "expanded[other] = expanded.get(other, 0.0) + synonym_weight * weight",
     "expanded[other] = expanded.get(other, 0.0) + weight"),
    ("field_boost_flat", "weights.py",
     'boost = float(cfg["field_boosts"].get(field, 1.0))',
     "boost = 1.0"),
    ("idf_inverted", "weights.py",
     "term: round(math.log(1 + total / count), 6)",
     "term: round(math.log(1 + count / total), 6)"),
    ("shard_modulo_off_by_one", "sharding.py",
     "return int(seed, 16) % int(shard_count)",
     "return int(seed, 16) % (int(shard_count) + 1)"),
    ("checksum_unsorted", "sharding.py",
     "for doc_id in sorted(documents)\n    ]",
     "for doc_id in reversed(sorted(documents))\n    ]"),
    ("index_version_wrong", "indexer.py",
     '"version": 2,',
     '"version": 1,'),
    ("phrase_bonus_dropped", "ranking.py",
     'score += float(cfg["phrase_bonus"])',
     "score += 0.0"),
    ("popularity_signal_dropped", "ranking.py",
     'score += float(cfg["popularity_weight"]) * math.log1p(min(popularity, cap))',
     "score += 0.0"),
    ("popularity_cap_ignored", "ranking.py",
     "math.log1p(min(popularity, cap))",
     "math.log1p(popularity)"),
    ("recency_signal_dropped", "ranking.py",
     'score += float(cfg["recency_weight"]) * (0.5 ** (age_days / half_life))',
     "score += 0.0"),
    ("category_filter_inverted", "ranking.py",
     'if category is not None and record.get("category") != category:',
     'if category is not None and record.get("category") == category:'),
    ("locale_filter_inverted", "ranking.py",
     'if locale is not None and record.get("locale") != locale:',
     'if locale is not None and record.get("locale") == locale:'),
    ("sort_ascending", "ranking.py",
     'results.sort(key=lambda item: (-item["score"], -item["_pop"], item["id"]))',
     'results.sort(key=lambda item: (item["score"], item["_pop"], item["id"]))'),
    ("pagination_offset_ignored", "ranking.py",
     "page = results[offset:offset + limit]",
     "page = results[:limit]"),
    ("query_synonyms_dropped", "synonyms.py",
     "weighted[other] = max(weighted.get(other, 0.0),",
     "weighted[other] = max(weighted.get(other, 0.0), 0.0 *"),
    ("checkpoint_resume_skipped", "migration.py",
     'if saved.get("input_sha256") == digest and not saved.get("complete"):',
     'if False and saved.get("input_sha256") == digest and not saved.get("complete"):'),
    ("backup_not_kept", "migration.py",
     'shutil.copyfile(output, str(output) + ".bak")',
     "pass  # backup skipped by mutant"),
    ("validation_overlap_inverted", "validation.py",
     "overlaps.append(len(set(found_ids) & set(legacy)) / len(legacy))",
     "overlaps.append(1 - len(set(found_ids) & set(legacy)) / len(legacy))"),
    ("rollback_always_false", "migration.py",
     "    shutil.copyfile(backup, output_path)\n    return True",
     "    return False"),
]


def prepare(destination):
    shutil.copytree(ROOT, destination, ignore=shutil.ignore_patterns(
        ".git", "__pycache__", "*.pyc"))
    subprocess.run(["patch", "-p1", "--silent", "-i", "solution/reference.patch"],
                   cwd=destination, check=True)


def main():
    results = []
    env = dict(os.environ)
    env.update({"PYTHONHASHSEED": "0", "PYTHONDONTWRITEBYTECODE": "1"})
    for key in ("PGHOST", "REDIS_HOST", "REQUIRE_LIVE_INFRA"):
        env.pop(key, None)
    with tempfile.TemporaryDirectory() as tmp:
        base = pathlib.Path(tmp) / "base"
        prepare(base)
        originals = {}
        for name, filename, needle, replacement in MUTANTS:
            target = base / PKG / filename
            if filename not in originals:
                originals[filename] = target.read_text(encoding="utf-8")
            original = originals[filename]
            if needle not in original:
                results.append({"mutant": name, "status": "anchor_missing"})
                print("%s: anchor missing" % name)
                continue
            target.write_text(original.replace(needle, replacement, 1),
                              encoding="utf-8")
            run = subprocess.run(
                [sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests"],
                cwd=base, capture_output=True, text=True, env=env)
            status = "killed" if run.returncode != 0 else "survived"
            results.append({"mutant": name, "status": status})
            print("%s: %s" % (name, status))
            target.write_text(original, encoding="utf-8")
    killed = sum(1 for item in results if item["status"] == "killed")
    report = {
        "mutants_total": len(results),
        "mutants_killed": killed,
        "kill_rate": round(killed / len(results), 6) if results else 0.0,
        "results": results,
    }
    out = ROOT / "eval_logs/mutation_report.json"
    if os.environ.get("MUTATION_OUT"):
        out = pathlib.Path(os.environ["MUTATION_OUT"])
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("mutation kill rate: %d/%d = %s" % (killed, len(results), report["kill_rate"]))
    return 0 if report["kill_rate"] >= 0.95 else 1


if __name__ == "__main__":
    raise SystemExit(main())

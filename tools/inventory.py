"""Inventory a Direct File fact dictionary: what is there and how much our engine can run.

Usage: python tools/inventory.py vendor/direct-file-ty2024/tax
"""
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ledgerline.factgraph import SUPPORTED, FactDictionary  # noqa: E402


def main(src: str) -> None:
    d = FactDictionary.load(src)
    facts = list(d.facts.values())
    derived = [f for f in facts if f.derived is not None]
    simple = lambda f: not any("*" in p or p.startswith("..") for p in d.dependencies(f))  # noqa: E731
    runnable = [f for f in derived if d.operators_used(f) <= SUPPORTED and simple(f)]
    missing = Counter(op for f in derived for op in d.operators_used(f) - SUPPORTED)

    print(f"facts: {len(facts)}  writable: {sum(f.writable_type is not None for f in facts)}"
          f"  derived: {len(derived)}  tagged for MeF export: {sum(f.export_mef for f in facts)}")
    print(f"derived facts our engine can already evaluate: {len(runnable)} of {len(derived)}"
          f" ({100 * len(runnable) // len(derived)}%)")
    print("\nper module (facts / derived / runnable):")
    for m in sorted({f.module for f in facts}):
        mf = [f for f in facts if f.module == m]
        md = [f for f in mf if f.derived is not None]
        print(f"  {m:28} {len(mf):4} {len(md):4} {sum(f in runnable for f in md):4}")
    print("\noperators still to implement (derived facts using each):")
    for op, n in missing.most_common():
        print(f"  {op:22} {n}")


if __name__ == "__main__":
    main(sys.argv[1])

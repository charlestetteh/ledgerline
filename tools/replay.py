"""Replay Direct File scenarios and report which headline facts our engine can compute.

Usage: python tools/replay.py <dictionary dir> <scenario dir> [fact paths...]
"""
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ledgerline.factgraph import FactDictionary, UnknownFact, UnsupportedOperator, Vec  # noqa: E402
from ledgerline.scenario import load_scenario  # noqa: E402

HEADLINE = ["/agi", "/taxableIncome", "/totalTax", "/totalPayments", "/overpayment", "/balanceDue"]


def main(dict_dir: str, scen_dir: str, paths: list[str]) -> None:
    d = FactDictionary.load(dict_dir)
    paths = paths or HEADLINE
    blockers: Counter[str] = Counter()
    ok = 0
    files = sorted(Path(scen_dir).glob("*.json"))
    for f in files:
        g, _ = load_scenario(d, f)
        row, good = [], True
        for p in paths:
            try:
                r = g.result(p)
                row.append("vector" if isinstance(r, Vec) else
                           (str(r.value) + ("" if r.complete else "?")) if r.has_value else "incomplete")
            except UnsupportedOperator as e:
                blockers[e.op] += 1
                row.append(f"<{e.op}>")
                good = False
            except (UnknownFact, Exception) as e:  # noqa: BLE001
                blockers[type(e).__name__ + ": " + re.sub(r"#[0-9a-f-]{36}", "#id", str(e))[:90]] += 1
                row.append("error")
                good = False
        ok += good
        print(f"{f.stem[:44]:44} " + "  ".join(row))
    print(f"\nscenarios where every requested fact computed: {ok} of {len(files)}")
    for b, n in blockers.most_common():
        print(f"  blocked by {b}: {n}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3:])

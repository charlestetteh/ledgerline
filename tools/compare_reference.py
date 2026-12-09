"""Compare our engine with reference results from Direct File's original engine.

Usage: python tools/compare_reference.py <dictionary dir> <scenario dir> <reference dir> [-v]

The reference directory holds one .tsv per scenario, written by tools/reference/DumpFacts.scala.
Every fact in the dictionary is compared: whether it has a value, whether it is complete, and
the value itself.
"""
import re
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ledgerline.factgraph import (Coll, FactDictionary, Item, Result, UnknownFact,  # noqa: E402
                                  UnsupportedOperator, Vec)
from ledgerline.scenario import load_scenario  # noqa: E402


def show(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, Fraction):
        return f"R{v.numerator}/{v.denominator}"
    if isinstance(v, (Decimal, int, str)):
        return str(v)
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, Coll):
        return "Collection(Vector(" + ", ".join(v.ids) + "))"
    if isinstance(v, Item):
        return f"CollectionItem({v.id})"
    if isinstance(v, (tuple, list)):
        return "List(" + ", ".join(v) + ")"
    if isinstance(v, frozenset):
        return None
    return None  # structured values (address, TIN, ...) are compared on state only


def ref_value(text):
    if re.fullmatch(r"-?\d+/-?\d+", text):
        f = Fraction(text)
        return f"R{f.numerator}/{f.denominator}"
    return text


def parse(line):
    parts = line.rstrip("\n").split("\t")
    path, size, rest = parts[0], parts[1], parts[2:]
    if size == "ERROR":
        return path, None, None
    items, cur = [], []
    for tok in rest:
        if tok == "|":
            items.append(cur)
            cur = []
        else:
            cur.append(tok)
    if cur or size == "-1":
        items.append(cur)
    out = [(i[0] == "1", i[1] == "1", i[2] if len(i) > 2 else "") for i in items if len(i) >= 2]
    return path, size != "-1", out


# The reference results were produced at this moment; <Today> facts depend on it.
REFERENCE_NOW = datetime(2026, 12, 9, 6, 48, tzinfo=timezone.utc)


def compare(g, reference_text):
    """Yield (path, kind, detail) for every fact in one reference file; kind is "match" or a reason."""
    g.now = REFERENCE_NOW
    for line in reference_text.splitlines():
        path, _, ref = parse(line)
        if path == "/" or ref is None:
            continue
        detail = ""
        try:
            r = g.result(path)
        except UnsupportedOperator as e:
            kind = f"not implemented: {e.op}"
        except (UnknownFact, Exception) as e:  # noqa: BLE001
            kind = f"our error: {type(e).__name__}"
        else:
            ours = list(r.items) if isinstance(r, Vec) else [r]
            if len(ours) != len(ref):
                kind = "different number of items"
            else:
                kind = "match"
                for o, (has, complete, text) in zip(ours, ref):
                    if o.has_value != has:
                        kind = "has-value differs"
                    elif o.complete != complete:
                        kind = "completeness differs"
                    elif has and show(o.value) is not None and show(o.value) != ref_value(text):
                        kind = "value differs"
                    if kind != "match":
                        detail = f"ours={o} reference={(has, complete, text)}"
                        break
        yield path, kind, detail


def main(dict_dir, scen_dir, ref_dir, verbose):
    d = FactDictionary.load(dict_dir)
    kinds = Counter()
    by_fact = defaultdict(Counter)
    examples = {}
    total = 0
    for ref_file in sorted(Path(ref_dir).glob("*.tsv")):
        g, _ = load_scenario(d, Path(scen_dir) / (ref_file.stem + ".json"))
        for path, kind, detail in compare(g, ref_file.read_text()):
            total += 1
            kinds[kind] += 1
            if kind != "match":
                by_fact[kind][path] += 1
                examples.setdefault((kind, path), f"{ref_file.stem}: {detail}")
    print(f"compared {total} fact results across {len(list(Path(ref_dir).glob('*.tsv')))} returns")
    for kind, n in kinds.most_common():
        print(f"  {kind}: {n} ({100 * n / total:.2f}%)")
    for kind, facts in by_fact.items():
        print(f"\n{kind}: {len(facts)} distinct facts")
        for path, n in facts.most_common(None if verbose else 12):
            print(f"  {n:4} {path}   {examples.get((kind, path), '')[:230]}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], "-v" in sys.argv)

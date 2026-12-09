#!/usr/bin/env python3
"""Compare the e-file mapping with the IRS schema package.

    python3 tools/check_mef_mapping.py [path-to-unzipped-schema-package]

Reports facts the mapping names that the rules do not have, then, document by document, element
names the schema does not know, required elements nothing writes, and elements out of order.
Run it when a schema package arrives and after every change to rules/mef/.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ledgerline.factgraph import FactDictionary  # noqa: E402
from ledgerline.mef import mapping, schema  # noqa: E402


def main() -> int:
    rmap = mapping.load()
    dictionary = FactDictionary.load(Path(__file__).resolve().parent.parent / "rules" / f"ty{rmap.year}")
    status = 0
    missing = mapping.check_facts(rmap, dictionary)
    print(f"Facts named by the mapping that the rules do not have: {len(missing)}")
    for m in missing:
        print("  " + m)
        status = 1
    pending = mapping.unverified(rmap)
    print(f"Parts not yet marked verified: {', '.join(pending) or 'none'}")
    try:
        findings = schema.crosscheck(rmap, sys.argv[1] if len(sys.argv) > 1 else None)
    except schema.SchemasMissing as e:
        print(f"\n{e}")
        return status or 2
    print(f"\nDifferences from the schemas: {len(findings)}")
    for f in findings:
        print("  " + str(f))
    return 1 if findings else status


if __name__ == "__main__":
    sys.exit(main())

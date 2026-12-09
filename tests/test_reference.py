"""Every fact, on every saved return, against Direct File's original Scala engine.

vendor/direct-file-ty2024/reference/facts.tar.xz holds what the original engine computed for all
3,030 facts on each of the 161 scenarios (produced with tools/reference/DumpFacts.scala). Our engine
must agree on whether each fact has a value, whether it is complete, and the value.
Structured values (addresses, TINs, EINs, bank accounts) are compared on state only.
"""
import sys
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from compare_reference import compare  # noqa: E402

from ledgerline.factgraph import FactDictionary  # noqa: E402
from ledgerline.scenario import load_scenario  # noqa: E402

VENDOR = ROOT / "vendor" / "direct-file-ty2024"
DICTIONARY = FactDictionary.load(VENDOR / "tax")

# The original engine rejects one scenario's imported address as invalid when loading it.
# We do not validate entered values yet, so these two facts differ in that one scenario.
KNOWN = {
    ("edc-failing-validation-dev", "/importedPrimaryFilerAddress"),
    ("edc-failing-validation-dev", "/aboutYouDataWasEdited"),
}

with tarfile.open(VENDOR / "reference" / "facts.tar.xz") as tar:
    REFERENCE = {Path(m.name).stem: tar.extractfile(m).read().decode()
                 for m in tar.getmembers() if m.name.endswith(".tsv")}


def test_reference_covers_every_scenario():
    assert len(REFERENCE) == 161


@pytest.mark.parametrize("name", sorted(REFERENCE))
def test_matches_original_engine(name):
    g, _ = load_scenario(DICTIONARY, VENDOR / "scenarios" / f"{name}.json")
    checked, differences = 0, []
    for path, kind, detail in compare(g, REFERENCE[name]):
        checked += 1
        if kind != "match" and (name, path) not in KNOWN:
            differences.append(f"{path}: {kind} {detail}")
    assert checked == 3030
    assert differences == []

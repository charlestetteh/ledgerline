"""Replay Direct File's saved TY2024 returns through our engine.

The scenario files hold inputs only, so the expected figures come from elsewhere:
an independent re-computation of the tax tables and standard deduction written
here from the TY2024 law, plus the few "golden" values Direct File published.
Credits (EITC, child tax credit, ...) are computed but not independently checked yet.
"""
from decimal import ROUND_HALF_UP
from decimal import Decimal as D
from pathlib import Path

import pytest

from ledgerline.factgraph import FactDictionary
from ledgerline.scenario import load_scenario

VENDOR = Path(__file__).resolve().parent.parent / "vendor" / "direct-file-ty2024"
SCENARIOS = sorted((VENDOR / "scenarios").glob("*.json"))
DICTIONARY = FactDictionary.load(VENDOR / "tax")

# TY2024 ordinary-income brackets: (top of bracket, percent)
BRACKETS = {
    "single": [(11600, 10), (47150, 12), (100525, 22), (191950, 24), (243725, 32), (609350, 35)],
    "mfj": [(23200, 10), (94300, 12), (201050, 22), (383900, 24), (487450, 32), (731200, 35)],
    "hoh": [(16550, 10), (63100, 12), (100500, 22), (191950, 24), (243700, 32), (609350, 35)],
    "mfs": [(11600, 10), (47150, 12), (100525, 22), (191950, 24), (243725, 32), (365600, 35)],
}
STATUS = {"single": "single", "marriedFilingJointly": "mfj", "qualifiedSurvivingSpouse": "mfj",
          "headOfHousehold": "hoh", "marriedFilingSeparately": "mfs"}
STANDARD = {"single": 14600, "mfj": 29200, "hoh": 21900, "mfs": 14600}


def table_income(ti: D) -> D:
    """The Tax Table taxes the midpoint of each row; $100,000 and over uses the exact amount."""
    if ti < 5:
        return D(0)
    if ti < 15:
        return D(10)
    if ti < 25:
        return D(20)
    if ti < 3000:
        return (ti // 25) * 25 + D("12.5")
    if ti < 100000:
        return (ti // 50) * 50 + 25
    return ti


def independent_tax(taxable: D, status: str) -> D:
    x, tax, low = table_income(taxable), D(0), D(0)
    for high, rate in BRACKETS[status] + [(10**12, 37)]:
        if x > low:
            tax += (min(x, D(high)) - low) * rate / 100
        low = D(high)
    return tax.quantize(D(1), rounding=ROUND_HALF_UP)


def test_all_scenarios_are_present():
    assert len(SCENARIOS) == 161


@pytest.mark.parametrize("file", SCENARIOS, ids=lambda f: f.stem)
def test_scenario(file):
    g, skipped = load_scenario(DICTIONARY, file)
    assert skipped == []
    for path in ["/agi", "/taxableIncome", "/totalTax", "/totalPayments", "/overpayment", "/balanceDue"]:
        assert g.is_complete(path), path

    status = STATUS[g.get("/filingStatus")]
    assert g.get("/tentativeTaxFromTaxableIncome") == independent_tax(g.get("/taxableIncome"), status)

    if not g.get("/treatFilersAsDependents"):
        each = 1950 if status in ("single", "hoh") else 1550
        expected = STANDARD[status] + each * g.get("/additionalStandardDeductionItems")
        assert g.get("/standardDeduction") == expected

    assert g.get("/overpayment") * g.get("/balanceDue") == 0  # never both a refund and a balance


def test_single_50k_matches_hand_computed_return():
    g, _ = load_scenario(DICTIONARY, VENDOR / "scenarios" / "single-50k-no-credits.json")
    assert g.get("/agi") == D("49667.00")  # 50,000 wages less 333 student loan interest
    assert g.get("/taxableIncome") == D("35067.00")  # less 14,600 standard deduction
    assert g.get("/totalTax") == D("3977.00")  # Tax Table row 35,050-35,100, single
    assert g.get("/overpayment") == D("11023.00")  # 15,000 withheld


def test_ats_1_matches_direct_file_golden_values():
    g, _ = load_scenario(DICTIONARY, VENDOR / "scenarios" / "ats-1.json")
    assert g.get("/standardOrItemizedDeductions") == D("14600.00")
    assert g.get("/agi") == D("39674.00")
    assert g.get("/totalIncome") == D("39674.00")
    assert not g.is_complete("/achPaymentDate")

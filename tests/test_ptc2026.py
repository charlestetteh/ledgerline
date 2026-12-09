"""Premium tax credit, 2026 changes. Expected figures come from the IRS draft 2026 Instructions for
Form 8962 (dated 2026-10-20), the 2025 HHS poverty guidelines, and arithmetic done here by hand.
Inputs are Direct File's saved test returns; nothing here is a real person."""
import importlib.util
from decimal import Decimal as D
from fractions import Fraction

import pytest

from test_ty2026 import ROOT, load, wages_key

# Table 2 of the draft 2026 instructions, as read from the IRS draft: line 5 percent -> applicable figure
IRS_DRAFT_TABLE_2 = {
    100: "0.0210", 132: "0.0210", 133: "0.0314", 134: "0.0320", 135: "0.0326", 140: "0.0357", 149: "0.0413",
    150: "0.0419", 151: "0.0424", 175: "0.0540", 199: "0.0655", 200: "0.0660", 201: "0.0664", 225: "0.0752",
    249: "0.0840", 250: "0.0844", 251: "0.0847", 275: "0.0920", 299: "0.0993", 300: "0.0996", 400: "0.0996",
}

NO_ADVANCE_108_PERCENT = "nj-box-14"                       # single, $17,000, benchmark plan $10,000
ADVANCE_288_PERCENT = "ptc-annual-amounts-rounding"        # $45,100, $300 advance, benchmark $3,001
ADVANCE_372_PERCENT = "ptc-edit-has-annual-zero-cov-months"  # single, $58,300, $2,000 advance
ZERO_INCOME_NO_ADVANCE = "ptc-no-aptc-negative-magi"


@pytest.fixture(scope="module")
def generator():
    spec = importlib.util.spec_from_file_location("make_ty2026", ROOT / "tools" / "make_ty2026.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_generated_table_matches_the_irs_draft(generator):
    for percent, figure in IRS_DRAFT_TABLE_2.items():
        assert generator.applicable_figure_2026(percent) == int(D(figure) * 10000), percent


def test_table_never_falls_as_income_rises(generator):
    figures = [generator.applicable_figure_2026(p) for p in range(0, 402)]
    assert figures == sorted(figures)
    assert figures[0] == 210 and figures[-1] == 996


@pytest.mark.parametrize("scenario, size, poverty_line, percent, figure", [
    (NO_ADVANCE_108_PERCENT, 1, 15650, 108, "0.0210"),      # 17,000 / 15,650 = 1.086, shown as 108
    ("npe-form-2441-without-cdcc", 3, 26650, 187, "0.0597"),  # 4.19 + 37/50 of 2.41 = 5.9734
    (ADVANCE_288_PERCENT, 1, 15650, 288, "0.0960"),          # 8.44 + 38/50 of 1.52 = 9.5952
    (ADVANCE_372_PERCENT, 1, 15650, 372, "0.0996"),
])
def test_poverty_line_percent_and_figure(scenario, size, poverty_line, percent, figure):
    g = load(scenario)
    assert g.get("/taxFamilySize") == size
    assert g.get("/federalPovertyLevelThreshold") == D(poverty_line)
    assert g.get("/householdIncomeAsPercent") == percent
    assert Fraction(g.get("/applicableFigure")) == Fraction(figure)


def test_credit_is_the_benchmark_premium_less_the_contribution():
    g = load(NO_ADVANCE_108_PERCENT)
    # contribution 17,000 x 0.0210 = 357; benchmark 10,000 - 357 = 9,643; the plan itself cost 10,000
    assert g.get("/annualMaxPremiumAssitance") == D(9643)
    assert g.get("/totalPtcAmountAllowed") == D(9643)
    assert g.get("/netPtcAmount") == D(9643)


def test_excess_advance_payments_are_repaid_in_full():
    g = load(ADVANCE_372_PERCENT)
    # contribution 58,300 x 0.0996 = 5,807 against a 12,000 benchmark, but no coverage months count,
    # so no credit is allowed and the whole 2,000 advance comes back. The 2025 cap would have been lower.
    assert g.get("/totalPtcAmountAllowed") == 0
    assert g.get("/netPtcAmountWhenNegative") == D(2000)
    assert g.get("/lesserOfNetPtcAmountAndRepaymentLimitation") == D(2000)
    assert g.get("/isRepaymentLimitationIsActive") is False
    assert g.get("/totalAdditionalTaxesOwed") == D(2000)
    assert g.get("/totalTax") == g.get("/tentativeTaxFromTaxableIncome") + 2000

    h = load(ADVANCE_288_PERCENT)
    # contribution 45,100 x 0.0960 = 4,330, more than the 3,001 benchmark: no credit, repay the 300
    assert h.get("/totalPtcAmountAllowed") == 0
    assert h.get("/totalAdditionalTaxesOwed") == D(300)


def test_over_400_percent_there_is_no_credit_and_everything_is_repaid():
    g = load(ADVANCE_372_PERCENT)
    assert g.is_complete("/notPtcApplicableTaxPayer") is False or g.get("/notPtcApplicableTaxPayer") is False
    key = sorted(k for k in g._values if k.endswith("/writableWages"))[0]
    g.set(key, g._values[key] + D(10000))                    # 68,300 is over 4 x 15,650 = 62,600
    assert g.get("/householdIncomeAsPercent") == 401
    assert g.get("/notPtcApplicableTaxPayer") is True
    assert g.get("/qualifiedForPtc") is False
    assert g.get("/totalAdditionalTaxesOwed") == D(2000)

    high = load("ptc-high-income")                           # joint, 90,125 against 4 x 21,150 = 84,600
    assert high.get("/householdIncomeAsPercent") == 401
    assert high.get("/notPtcApplicableTaxPayer") is True
    assert high.get("/qualifiedForPtc") is False


def test_just_under_400_percent_still_qualifies():
    g = load(NO_ADVANCE_108_PERCENT)
    key = wages_key(g)
    g.set(key, D(62600))                                     # exactly 400 percent of 15,650
    assert g.get("/householdIncomeAsPercent") == 400
    # contribution 62,600 x 0.0996 = 6,235; credit 10,000 - 6,235 = 3,765
    assert g.get("/annualMaxPremiumAssitance") == D(3765)
    g.set(key, D(62601))
    assert g.get("/householdIncomeAsPercent") == 401
    assert g.get("/qualifiedForPtc") is False


def test_under_100_percent_the_immigration_exception_is_gone():
    g = load(ZERO_INCOME_NO_ADVANCE)
    g.set("/writableBelow100ThresholdAndNotEligibleForMedicaidBecauseOfImmigrationStatus", True)
    assert g.get("/notPtcApplicableTaxPayer") is True
    assert g.get("/qualifiedForPtc") is False

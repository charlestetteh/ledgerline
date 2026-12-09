"""Ohio IT 1040 and SD 100, tax year 2026 (draft booklet figures). Worked by hand, plus an
independent recomputation of the main path over every saved return."""
import datetime
from decimal import ROUND_HALF_UP
from decimal import Decimal as D

import pytest

from ledgerline.ohio import apply_school_district, school_districts
from test_self_employment import with_business
from test_ty2026 import DICTIONARY, SCENARIOS, load, primary, wages_key
from ledgerline.scenario import load_scenario


def r(x) -> D:
    return D(x).quantize(D(1), rounding=ROUND_HALF_UP)


def ohio_tax(nonbusiness: D) -> D:
    return D(0) if nonbusiness <= 26050 else r(332 + D("0.0275") * (nonbusiness - 26050))


def exemption_each(magi: D) -> int:
    return 2400 if magi <= 40000 else 2150 if magi <= 80000 else 1900 if magi < 500000 else 0


def test_booklet_example():
    assert ohio_tax(D(68050)) == 1487          # the draft booklet's own worked example


def test_single_50k():
    g = load("single-50k-no-credits")
    g.set("/ohioTaxWithheld", 1500)
    assert g.get("/ohioAgi") == D(49667)
    assert g.get("/ohioExemptions") == D(2150)             # MAGI between 40,001 and 80,000
    assert g.get("/ohioIncomeTaxBase") == D(47517)
    assert g.get("/ohioNonbusinessTax") == D(922)          # 332 + 2.75% x 21,467 = 922.34
    assert g.get("/ohioNonrefundableCredits") == 0
    assert g.get("/ohioTotalTax") == D(922)
    assert g.get("/ohioOverpayment") == D(578)
    assert g.get("/ohioTaxDue") == 0


def test_zero_bracket_and_exemption_credit():
    g = load("single-50k-no-credits")
    g.set(wages_key(g), 28000)                             # AGI 27,667; base 25,267 is inside the zero bracket
    assert g.get("/ohioExemptions") == D(2400)
    assert g.get("/ohioTotalTax") == 0
    g.set(wages_key(g), 32000)                             # AGI 31,667; base 29,267
    assert g.get("/ohioNonbusinessTax") == D(420)          # 332 + 2.75% x 3,217 = 420.47
    assert g.get("/ohioExemptionCredit") == D(20)          # MAGI less exemptions is under 30,000
    assert g.get("/ohioTotalTax") == D(400)


def test_exemption_tiers():
    g = load("single-50k-no-credits")
    for wages, each in ((40333, 2400), (40334, 2150), (80333, 2150), (80334, 1900)):
        g.set(wages_key(g), wages)                         # AGI is wages less 333 of student loan interest
        assert g.get("/ohioMagi") == D(wages - 333)
        assert g.get("/ohioExemptions") == D(each), wages


def test_senior_and_retirement_income_credits():
    g = load("single-50k-no-credits")
    g.set(primary(g) + "/dateOfBirth", datetime.date(1950, 6, 1))
    g.set("/ohioRetirementIncome", 6000)
    assert g.get("/ohioRetirementIncomeCredit") == D(130)
    assert g.get("/ohioSeniorCitizenCredit") == D(50)
    assert g.get("/ohioTotalTax") == D(742)                # 922 - 180
    for income, credit in ((500, 0), (501, 25), (1500, 25), (3000, 50), (5000, 80), (8000, 130), (8001, 200)):
        g.set("/ohioRetirementIncome", income)
        assert g.get("/ohioRetirementIncomeCredit") == D(credit), income


def test_adjustments():
    g = load("single-50k-no-credits")
    g.set("/ohioNonOhioMunicipalInterest", 1000)
    g.set("/ohioFederalObligationInterest", 400)
    g.set("/ohioOtherDeductions", 250)
    assert g.get("/ohioAgi") == D(50017)                   # 49,667 + 1,000 - 650


def test_business_income_deduction_and_school_district():
    g = load("single-50k-no-credits")
    g = with_business(g, primary(g), receipts1099Nec=30000, otherReceipts=2000, supplies=4000,
                      carAndTruckExpenses=3000, deductibleMeals=500)
    assert g.get("/agi") == D(72436)                       # see tests/test_self_employment.py
    assert g.get("/ohioBusinessIncomeDeduction") == D(24500)
    assert g.get("/ohioAgi") == D(47936)
    assert g.get("/ohioMagi") == D(72436)
    assert g.get("/ohioExemptions") == D(2150)
    assert g.get("/ohioTaxableBusinessIncome") == 0
    assert g.get("/ohioNonbusinessTax") == D(875)          # 332 + 2.75% x (45,786 - 26,050) = 874.74
    assert g.get("/sd100Tax") == 0                         # no district entered yet

    d = apply_school_district(g, "2307")
    assert d.name == "Pickerington LSD" and not d.earned_income_base
    assert g.get("/sd100TaxBase") == D(70286)              # MAGI 72,436 less 2,150
    assert g.get("/sd100Tax") == D(703)                    # 1% = 702.86

    apply_school_district(g, "2305")                       # Lancaster CSD: 1.5% on earned income
    assert g.get("/sd100EarnedIncome") == D(72626)         # 50,000 wages + 22,626 net earnings
    assert g.get("/sd100TaxBase") == D(72436)              # limited to modified AGI
    assert g.get("/sd100Tax") == D(1087)                   # 1.5% = 1,086.54

    apply_school_district(g, "2503")                       # not in the table: no school district tax
    assert g.get("/sd100Tax") == 0


def test_school_district_senior_credit_and_payments():
    g = load("single-50k-no-credits")
    apply_school_district(g, "2307")
    assert g.get("/sd100Tax") == D(475)                    # 1% x (49,667 - 2,150) = 475.17
    g.set(primary(g) + "/dateOfBirth", datetime.date(1950, 6, 1))
    assert g.get("/sd100Tax") == D(425)
    g.set("/ohioSchoolDistrictTaxWithheld", 500)
    assert g.get("/sd100Overpayment") == D(75)


def test_joint_filing_credit():
    g = load("hsa-mfj-one-8889-v2")
    agi = g.get("/agi")
    count = g.get("/ohioExemptionCount")
    assert count >= 2
    exemptions = count * exemption_each(agi)
    tax = ohio_tax(max(D(0), agi - exemptions))
    assert g.get("/ohioTaxBeforeCredits") == tax
    g.set("/ohioSpousesEachHaveQualifyingIncome", True)
    left = g.get("/ohioTaxLessFirstCredits")
    base = agi - exemptions
    pct = D(20) if base <= 25000 else D(15) if base <= 50000 else D(10) if base <= 75000 else D(5)
    assert g.get("/ohioJointFilingCredit") == min(D(650), r(left * pct / 100))
    assert g.get("/ohioJointFilingCredit") > 0


def test_school_district_table():
    d = school_districts()
    assert len(d) == 214
    assert all(len(k) == 4 and k.isdigit() for k in d)
    assert all(D("0.25") <= v.rate_percent <= D(2) for v in d.values())
    with pytest.raises(ValueError):
        apply_school_district(load("single-50k-no-credits"), "23")


@pytest.mark.parametrize("file", SCENARIOS, ids=lambda f: f.stem)
def test_main_path_recomputed_independently(file):
    g, _ = load_scenario(DICTIONARY, file)
    if not (g.is_complete("/totalTax") and g.is_complete("/totalPayments")):
        pytest.skip("this 2024 return lacks an answer 2026 rules need")
    agi = g.get("/agi") - g.get("/taxableSocialSecurityBenefits")
    people = (0 if g.get("/treatFilersAsDependents") else 2 if g.get("/isFilingStatusMFJ") else 1) \
        + g.get("/claimedDependentsCount")
    exemptions = people * exemption_each(agi)
    assert g.get("/ohioAgi") == agi
    assert g.get("/ohioExemptions") == exemptions
    tax = ohio_tax(max(D(0), agi - exemptions))
    assert g.get("/ohioTaxBeforeCredits") == tax
    assert 0 <= g.get("/ohioNonrefundableCredits") <= tax
    assert g.get("/ohioTotalTax") == tax - g.get("/ohioNonrefundableCredits")
    assert g.get("/ohioTaxDue") * g.get("/ohioOverpayment") == 0

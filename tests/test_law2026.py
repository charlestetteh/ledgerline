"""Non-itemizer charitable deduction (IRC 170(p)) and the child tax credit SSN test (IRC 24(h)(7)).
Expected figures are worked by hand. All data is invented or from Direct File's saved test inputs."""
from decimal import Decimal as D

from test_ty2026 import load

SINGLE_ONE_CHILD = "cdcc-hoh-net-allowable-less-than-zero"     # single, $50,000, one child under 17
JOINT_CHILD_AND_OTHER = "8862-ctc-no-eitc"                      # joint, $100,000, one child, one other dependent


def test_charity_deduction_lowers_taxable_income_not_agi():
    g = load("single-50k-no-credits")
    agi, taxable, deductions = g.get("/agi"), g.get("/taxableIncome"), g.get("/totalDeductions")
    assert g.get("/charitableDeductionForNonItemizers") == 0          # nothing entered
    g.set("/charitableCashContributions", D("600"))
    assert g.get("/charitableDeductionForNonItemizers") == D(600)
    assert g.get("/agi") == agi
    assert g.get("/totalDeductions") == deductions + 600
    assert g.get("/taxableIncome") == taxable - 600


def test_charity_deduction_is_capped_at_1000_or_2000_joint():
    g = load("single-50k-no-credits")
    taxable = g.get("/taxableIncome")
    g.set("/charitableCashContributions", D("1500"))
    assert g.get("/charitableDeductionForNonItemizers") == D(1000)
    assert g.get("/taxableIncome") == taxable - 1000

    j = load(JOINT_CHILD_AND_OTHER)
    taxable = j.get("/taxableIncome")
    j.set("/charitableCashContributions", D("5000"))
    assert j.get("/charitableDeductionLimit") == D(2000)
    assert j.get("/taxableIncome") == taxable - 2000


def test_charity_deduction_saves_tax_at_the_marginal_rate():
    g = load("single-50k-no-credits")
    before = g.get("/totalTax")
    g.set("/charitableCashContributions", D("1000"))
    assert before - g.get("/totalTax") == D(120)                       # 12 percent bracket


def test_child_credit_needs_a_filer_with_a_qualifying_ssn():
    g = load(SINGLE_ONE_CHILD)
    assert g.get("/ctcTaxpayerHasSsn") is True
    assert g.get("/totalCtc") == D(2200) and g.get("/totalCtcAndOdc") == D(2200)
    tax = g.get("/totalTax")
    g.set("/primaryFilerSsnEmploymentValidity", "notValid")
    assert g.get("/ctcTaxpayerHasSsn") is False
    assert g.get("/totalCtc") == 0
    assert g.get("/totalCtcAndOdc") == D(500)        # the child still counts for the other-dependent credit
    assert g.get("/additionalCtc") == 0
    assert g.get("/totalTax") == tax + 1700


def test_on_a_joint_return_one_spouse_is_enough():
    g = load(JOINT_CHILD_AND_OTHER)
    assert g.get("/totalCtc") == D(2200) and g.get("/totalCtcAndOdc") == D(2700)
    g.set("/primaryFilerSsnEmploymentValidity", "notValid")
    assert g.get("/ctcTaxpayerHasSsn") is True
    assert g.get("/totalCtcAndOdc") == D(2700)
    g.set("/secondaryFilerSsnEmploymentValidity", "notValid")
    assert g.get("/ctcTaxpayerHasSsn") is False
    assert g.get("/totalCtc") == 0
    assert g.get("/totalCtcAndOdc") == D(1000)       # two $500 credits

"""Schedule C, Schedule SE and the qualified business income deduction, tax year 2026.

Every expected figure is worked by hand in the comments from the forms' line instructions.
"""
from decimal import Decimal as D

from test_ty2026 import load, primary, secondary, wages_key


FORMS = {"receipts1099Nec": "/form1099Necs", "receipts1099K": "/form1099Ks"}


def with_business(g, owner, **amounts):
    g.set("/businesses", ["b1"])
    g.set("/businesses/#b1/filer", owner.rsplit("#", 1)[1])
    g.set("/businesses/#b1/materiallyParticipated", True)
    for k, v in amounts.items():
        if k in FORMS:  # a 1099 total: enter it as one form assigned to this business
            g.set(FORMS[k], ["f1"])
            g.set(f"{FORMS[k]}/#f1/business", "b1")
            g.set(f"{FORMS[k]}/#f1/writableAmount", v)
        else:
            g.set(f"/businesses/#b1/{k}", v)
    return g


def single(**amounts):
    g = load("single-50k-no-credits")
    return with_business(g, primary(g), **amounts)


def test_no_business_changes_nothing():
    g = load("single-50k-no-credits")
    assert g.get("/businessIncome") == 0
    assert g.get("/selfEmploymentTax") == 0
    assert g.get("/qualifiedBusinessIncomeDeduction") == 0
    assert g.get("/earnedIncomeSubtotal") == g.get("/employerIncomeSubtotal")
    assert g.get("/selfEmploymentOutOfScope") is False
    g.set("/businesses", [])
    assert g.get("/totalTax") == D(3781)


def test_wage_earner_with_a_side_business():
    g = single(receipts1099Nec=30000, otherReceipts=2000, supplies=4000, carAndTruckExpenses=3000,
               deductibleMeals=500)
    assert g.get("/primaryFilerSocialSecurityWagesAndTips") == 0      # this saved W-2 has no box 3 entry
    g.set(wages_key(g).replace("writableWages", "writableOasdiWages"), 50000)
    assert g.get("/primaryFilerSocialSecurityWagesAndTips") == D(50000)
    assert g.get("/businesses/#b1/netProfit") == D(24500)             # 32,000 - 7,500
    assert g.get("/primaryFilerNetEarningsFromSelfEmployment") == D(22626)  # 24,500 x 0.9235 = 22,625.75
    assert g.get("/primaryFilerSelfEmploymentSocialSecurityTax") == D(2806)  # x 12.4% = 2,805.62
    assert g.get("/primaryFilerSelfEmploymentMedicareTax") == D(656)         # x 2.9% = 656.15
    assert g.get("/selfEmploymentTax") == D(3462)
    assert g.get("/deductibleSelfEmploymentTax") == D(1731)
    assert g.get("/totalIncome") == D(74500)
    assert g.get("/agi") == D(72436)                                  # less 1,731 and 333 student loan interest
    assert g.get("/qualifiedBusinessIncome") == D(22769)              # 24,500 - 1,731
    assert g.get("/qualifiedBusinessIncomeDeduction") == D(4554)      # 20% = 4,553.80; income limit is higher
    assert g.get("/taxableIncome") == D(51782)                        # 72,436 - 16,100 - 4,554
    assert g.get("/tentativeTaxFromTaxableIncome") == D(6103)         # 5,800 + 22% x (51,775 - 50,400) = 6,102.50
    assert g.get("/totalTax") == D(9565)                              # plus 3,462 self-employment tax
    assert g.get("/overpayment") == D(5435)                           # 15,000 withheld
    assert g.get("/earnedIncomeSubtotal") == D(72769)                 # 50,000 + 24,500 - 1,731
    assert g.get("/selfEmploymentOutOfScope") is False


def test_social_security_part_stops_at_the_wage_base():
    g = single(otherReceipts=50000)
    g.set(wages_key(g), 170000)
    g.set(wages_key(g).replace("writableWages", "writableOasdiWages"), 170000)
    assert g.get("/primaryFilerNetEarningsFromSelfEmployment") == D(46175)
    assert g.get("/primaryFilerSelfEmploymentSocialSecurityBase") == D(14500)   # 184,500 - 170,000
    assert g.get("/primaryFilerSelfEmploymentSocialSecurityTax") == D(1798)
    assert g.get("/primaryFilerSelfEmploymentMedicareTax") == D(1339)           # 1,339.08
    assert g.get("/selfEmploymentTax") == D(3137)
    assert g.get("/deductibleSelfEmploymentTax") == D(1569)                     # 1,568.50 rounds up
    assert g.get("/selfEmploymentNeedsForm8959") is True                        # 216,175 is over 200,000
    assert g.get("/selfEmploymentOutOfScope") is True


def test_no_self_employment_tax_under_400_of_net_earnings():
    g = single(otherReceipts=430)
    assert g.get("/primaryFilerNetEarningsFromSelfEmployment") == D(397)
    assert g.get("/selfEmploymentTax") == 0
    assert g.get("/qualifiedBusinessIncomeDeduction") == D(86)        # 20% of 430; under 1,000 so no floor


def test_minimum_qualified_business_income_deduction():
    g = single(otherReceipts=1500)
    assert g.get("/selfEmploymentTax") == D(212)                      # 1,385: 171.74 -> 172 and 40.17 -> 40
    assert g.get("/qualifiedBusinessIncome") == D(1394)               # 1,500 - 106
    assert g.get("/qualifiedBusinessIncomeDeductionBeforeMinimum") == D(279)
    assert g.get("/qualifiedBusinessIncomeDeduction") == D(400)


def test_a_loss_is_flagged_and_reduces_income():
    g = single(otherReceipts=1000, supplies=6000)
    assert g.get("/businessIncome") == D(-5000)
    assert g.get("/selfEmploymentTax") == 0
    assert g.get("/qualifiedBusinessIncomeDeduction") == 0
    assert g.get("/totalIncome") == D(45000)
    assert g.get("/earnedIncomeSubtotal") == D(45000)
    assert g.get("/selfEmploymentHasLoss") is True
    assert g.get("/selfEmploymentOutOfScope") is True


def test_joint_return_computes_each_spouse_separately():
    g = load("hsa-mfj-one-8889-v2")
    g.set("/businesses", ["a", "b"])
    for b, owner, receipts in (("a", primary(g), 10000), ("b", secondary(g), 300)):
        g.set(f"/businesses/#{b}/filer", owner.rsplit("#", 1)[1])
        g.set(f"/businesses/#{b}/materiallyParticipated", True)
        g.set(f"/businesses/#{b}/otherReceipts", receipts)
    assert g.get("/primaryFilerSelfEmploymentTax") == D(1413)         # 9,235: 1,145.14 -> 1,145 and 267.82 -> 268
    assert g.get("/secondaryFilerSelfEmploymentTax") == 0             # 277 of net earnings is under 400
    assert g.get("/businessIncome") == D(10300)
    assert g.get("/selfEmploymentTax") == D(1413)
    assert g.get("/deductibleSelfEmploymentTax") == D(707)            # 706.50 rounds up


def test_not_materially_participating_is_flagged():
    g = single(otherReceipts=5000)
    g.set("/businesses/#b1/materiallyParticipated", False)
    assert g.get("/selfEmploymentNotMateriallyParticipating") is True
    assert g.get("/selfEmploymentOutOfScope") is True

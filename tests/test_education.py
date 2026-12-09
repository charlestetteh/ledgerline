"""Form 8863 education credits, tax year 2026. Expected figures are worked by hand."""
from decimal import Decimal as D

from test_ty2026 import load, wages_key

SSN = {"area": "123", "group": "00", "serial": "1234"}
ITIN = {"area": "912", "group": "70", "serial": "1234"}


def student(g, sid="s1", credit="americanOpportunity", expenses=5000, tin=SSN, **over):
    ids = list(g.get("/students").ids) if g.is_complete("/students") else []
    g.set("/students", ids + [sid])
    p = f"/students/#{sid}/"
    values = dict(fullName="Sam Student", tin=tin, creditType=credit, qualifiedExpenses=expenses,
                  institutionName="State College", institutionEin={"prefix": "12", "serial": "3456789"},
                  received1098T=True, aotcClaimedFourPriorYears=False, atLeastHalfTime=True,
                  completedFourYearsBeforeYear=False, felonyDrugConviction=False)
    values.update(over)
    for k, v in values.items():
        if v is not None:
            g.set(p + k, v)
    return g


def test_no_students_no_credit():
    g = load("single-50k-no-credits")
    assert g.get("/sched3Line3") == 0
    assert g.get("/americanOpportunityCredit") == 0
    assert g.get("/educationCreditProblem") is False
    assert g.get("/totalTax") == D(3781)


def test_american_opportunity_credit_full():
    g = student(load("single-50k-no-credits"))
    assert g.get("/students/#s1/tentativeAmericanOpportunityCredit") == D(2500)  # 2,000 + 25% x 2,000
    assert g.get("/refundableAmericanOpportunityCredit") == D(1000)              # 40%
    assert g.get("/nonrefundableEducationCredits") == D(1500)
    assert g.get("/totalTax") == D(2281)                                         # 3,781 - 1,500
    assert g.get("/overpayment") == D(13719)                                     # 15,000 + 1,000 - 2,281
    assert g.get("/educationCreditProblem") is False


def test_american_opportunity_small_expenses():
    g = student(load("single-50k-no-credits"), expenses=1500)
    assert g.get("/tentativeAmericanOpportunityCredit") == D(1500)
    g.set("/students/#s1/qualifiedExpenses", 2800)
    assert g.get("/tentativeAmericanOpportunityCredit") == D(2200)               # 2,000 + 25% x 800


def test_lifetime_learning_credit_caps_expenses_at_10000_per_return():
    g = student(load("single-50k-no-credits"), credit="lifetimeLearning", expenses=7000)
    assert g.get("/nonrefundableEducationCredits") == D(1400)
    student(g, "s2", credit="lifetimeLearning", expenses=5000)
    assert g.get("/nonrefundableEducationCredits") == D(2000)                    # 20% x 10,000
    assert g.get("/americanOpportunityCredit") == 0
    assert g.get("/totalTax") == D(1781)


def test_income_phaseout():
    g = student(load("single-50k-no-credits"))
    g.set(wages_key(g), 85000)
    assert g.get("/agi") == D(84667)                                             # 333 student loan interest still allowed
    # 90,000 - 84,667 = 5,333 of a 10,000 range: 2,500 x 0.5333 = 1,333.25
    assert g.get("/americanOpportunityCreditAfterPhaseout") == D(1333)
    assert g.get("/refundableAmericanOpportunityCredit") == D(533)               # 40% = 533.20
    assert g.get("/nonrefundableEducationCredits") == D(800)
    g.set(wages_key(g), 95000)
    assert g.get("/americanOpportunityCreditAfterPhaseout") == 0
    assert g.get("/nonrefundableEducationCredits") == 0


def test_refundable_part_barred_by_the_under_24_rule():
    g = student(load("single-50k-no-credits"))
    g.set("/refundableAmericanOpportunityCreditBarred", True)
    assert g.get("/americanOpportunityCredit") == 0
    assert g.get("/nonrefundableEducationCredits") == D(2500)


def test_nonrefundable_part_is_limited_by_tax():
    g = student(load("single-50k-no-credits"))
    g.set(wages_key(g), 20000)
    assert g.get("/tentativeTaxFromTaxableIncome") == D(358)                     # taxable 3,567, row midpoint 3,575
    assert g.get("/refundableAmericanOpportunityCredit") == D(1000)
    assert g.get("/nonrefundableEducationCredits") == D(358)
    assert g.get("/totalTax") == 0


def test_failed_tests_give_no_credit_and_raise_the_flag():
    g = student(load("single-50k-no-credits"), felonyDrugConviction=True)
    assert g.get("/tentativeAmericanOpportunityCredit") == 0
    assert g.get("/educationCreditProblem") is True
    g = student(load("single-50k-no-credits"), institutionEin=None)
    assert g.get("/tentativeAmericanOpportunityCredit") == 0
    g = student(load("single-50k-no-credits"), tin=ITIN, credit="lifetimeLearning")
    assert g.get("/nonrefundableEducationCredits") == 0                          # student needs an SSN in 2026
    assert g.get("/educationCreditProblem") is True


def test_married_filing_separately_cannot_claim():
    g = student(load("mfs-26k-no_credits"))
    assert g.get("/nonrefundableEducationCredits") == 0
    assert g.get("/americanOpportunityCredit") == 0
    assert g.get("/educationCreditProblem") is True

"""Writes rules/additions-ty2026/ohio.xml. Usage: python tools/gen/ohio.py"""
from pathlib import Path

from xmlkit import cmp, dep, derived, dollar, if_joint, module, op, or_zero, rate, sub, switch, writable

OUT = Path(__file__).resolve().parents[2] / "rules" / "additions-ty2026" / "ohio.xml"

HEADER = """ Ohio IT 1040 and SD 100 (school district income tax), tax year 2026.
     Written for Ledgerline from the Ohio Department of Taxation's DRAFT 2026 instruction booklet
     (marked subject to change until January 2027), the 2025 forms for line structure, and
     Ohio Revised Code 5747.02, 5747.025, 5747.05, 5747.054, 5747.055, 5747.71 and 5748.01.
     Recheck every figure against the final 2026 booklet before filing.
     In scope: a full-year Ohio resident who lived in one school district all year.
     Out of scope: part-year residents and nonresidents, more than one school district, amended
     returns, lump sum credits, business credits, and the resident credit worksheet (a
     preparer-computed resident credit can be entered).
     Assumptions:
       - Ohio business income is Schedule C net profit. Other business income (rents,
         pass-through entities) is not built.
       - Adjustments not listed here go in the "other additions" and "other deductions" entries,
         computed by the preparer from the Ohio Schedule of Adjustments.
       - Joint filing credit: each spouse is treated as having $500 of qualifying income when
         each has $500 of wages; otherwise the preparer confirms it. Business income that is
         deducted does not count.
       - Amounts are rounded to whole dollars line by line, as the booklet requires. """


def lt(a, b): return cmp("LessThan", a, b)
def le(a, b): return cmp("LessThanOrEqual", a, b)
def gt(a, b): return cmp("GreaterThan", a, b)
def ge(a, b): return cmp("GreaterThanOrEqual", a, b)
def floor0(x): return op("GreaterOf", dollar(0), x)
def is_true(path): return op("All", op("IsComplete", dep(path)), dep(path))


ADDITIONS = [("ohioNonOhioMunicipalInterest", "Interest and dividends from non-Ohio state and local obligations"),
             ("ohioOtherAdditions", "Other additions from the Ohio Schedule of Adjustments")]
DEDUCTIONS = [("ohioFederalObligationInterest", "Interest and dividends on U.S. obligations exempt from state tax"),
              ("ohioTaxableStateRefunds", "State and local income tax refunds included in federal AGI"),
              ("ohioMilitaryPayDeduction", "Military pay and uniformed services retirement income deductions"),
              ("ohioDisabilityAndSurvivorBenefits", "Disability and survivor benefits"),
              ("ohio529Contributions", "Ohio 529 and STABLE account contribution deductions"),
              ("ohioMedicalExpenseDeduction", "Unreimbursed medical expense deduction, from the worksheet"),
              ("ohioOtherDeductions", "Other deductions from the Ohio Schedule of Adjustments")]
ENTRIES = [("ohioRetirementIncome", "Retirement income that counts for the retirement income credit"),
           ("ohioOtherNonrefundableCredits", "Other nonrefundable credits, computed by the preparer"),
           ("ohioResidentCredit", "Resident credit for tax paid to another state, computed by the preparer"),
           ("ohioInterestPenalty", "Interest penalty on underpaid estimated tax (IT/SD 2210)"),
           ("ohioUseTax", "Unpaid use tax"),
           ("ohioTaxWithheld", "Ohio income tax withheld, from the Schedule of Ohio Withholding"),
           ("ohioEstimatedPayments", "Ohio estimated and extension payments and credit carried forward"),
           ("ohioRefundableCredits", "Refundable credits, computed by the preparer"),
           ("ohioSchoolDistrictTaxWithheld", "School district income tax withheld"),
           ("ohioSchoolDistrictEstimatedPayments", "School district estimated and extension payments and carryforward")]

f = [writable(f"/{k}", n) for k, n in ADDITIONS + DEDUCTIONS + ENTRIES]
f += [
    writable("/ohioSpousesEachHaveQualifyingIncome", "Each spouse has at least $500 of qualifying income (joint filing credit)", "<Boolean />"),
    writable("/ohioSchoolDistrictNumber", "School district number where the filer lived all year", "<String />",
             '<Limit type="Match">\n  <String>[0-9]{4}</String>\n</Limit>'),
    writable("/ohioSchoolDistrictHasIncomeTax", "The school district has an income tax", "<Boolean />"),
    writable("/ohioSchoolDistrictRatePercent", "School district income tax rate, in percent (1.25 means 1.25%)"),
    writable("/ohioSchoolDistrictUsesEarnedIncomeBase", "The district taxes earned income only", "<Boolean />"),

    # IT 1040
    derived("/ohioBusinessIncome", "Ohio business income (Schedule of Business Income)", dep("/businessIncome")),
    derived("/ohioBusinessIncomeDeduction", "Business income deduction",
            op("LesserOf", floor0(dep("/ohioBusinessIncome")),
               switch((dep("/isFilingStatusMFS"), dollar(125000)), ("else", dollar(250000)))),
            "The first $250,000 of business income ($125,000 married filing separately)."),
    derived("/ohioAdditions", "Total additions (IT 1040 line 2a)",
            op("Round", op("Add", *[or_zero(f"/{k}") for k, _ in ADDITIONS]))),
    derived("/ohioDeductions", "Total deductions (IT 1040 line 2b)",
            op("Round", op("Add", dep("/ohioBusinessIncomeDeduction"), dep("/taxableSocialSecurityBenefits"),
                           *[or_zero(f"/{k}") for k, _ in DEDUCTIONS])),
            "Taxable Social Security benefits and the business income deduction are taken automatically."),
    derived("/ohioAgi", "Ohio adjusted gross income (line 3)",
            sub(op("Add", dep("/agi"), dep("/ohioAdditions")), dep("/ohioDeductions"))),
    derived("/ohioMagi", "Modified adjusted gross income",
            op("Add", dep("/ohioAgi"), dep("/ohioBusinessIncomeDeduction")),
            "Ohio AGI plus the business income deduction."),
    derived("/ohioExemptionCount", "Number of exemptions",
            op("Add", switch((dep("/treatFilersAsDependents"), "<Int>0</Int>"),
                             (dep("/isFilingStatusMFJ"), "<Int>2</Int>"), ("else", "<Int>1</Int>")),
               dep("/claimedDependentsCount")),
            "The filer, the spouse on a joint return, and each dependent; none for a filer who can be claimed by someone else."),
    derived("/ohioExemptionAmountEach", "Exemption amount per person",
            switch((le(dep("/ohioMagi"), dollar(40000)), dollar(2400)),
                   (le(dep("/ohioMagi"), dollar(80000)), dollar(2150)),
                   (lt(dep("/ohioMagi"), dollar(500000)), dollar(1900)),
                   ("else", dollar(0))),
            "2026 draft booklet: $2,400 to $40,000 of MAGI, $2,150 to $80,000, $1,900 below $500,000, then nothing."),
    derived("/ohioExemptions", "Exemption amount (line 4)",
            op("Multiply", dep("/ohioExemptionCount"), dep("/ohioExemptionAmountEach"))),
    derived("/ohioIncomeTaxBase", "Ohio income tax base (line 5)", floor0(sub(dep("/ohioAgi"), dep("/ohioExemptions")))),
    derived("/ohioTaxableBusinessIncome", "Taxable business income (line 6)",
            floor0(sub(dep("/ohioBusinessIncome"), dep("/ohioBusinessIncomeDeduction")))),
    derived("/ohioTaxableNonbusinessIncome", "Taxable nonbusiness income (line 7)",
            floor0(sub(dep("/ohioIncomeTaxBase"), dep("/ohioTaxableBusinessIncome")))),
    derived("/ohioNonbusinessTax", "Nonbusiness income tax (line 8a)",
            switch((le(dep("/ohioTaxableNonbusinessIncome"), dollar(26050)), dollar(0)),
                   ("else", op("Round", op("Add", dollar(332), rate("275/10000", sub(dep("/ohioTaxableNonbusinessIncome"), dollar(26050))))))),
            "2026 draft booklet: nothing to $26,050, then $332 plus 2.75 percent of the excess."),
    derived("/ohioBusinessTax", "Business income tax, 3 percent (line 8b)",
            op("Round", rate("3/100", dep("/ohioTaxableBusinessIncome")))),
    derived("/ohioTaxBeforeCredits", "Income tax before credits (line 8c)",
            op("Add", dep("/ohioNonbusinessTax"), dep("/ohioBusinessTax"))),

    # Schedule of Credits
    derived("/ohioMagiLessExemptions", "MAGI less exemptions", sub(dep("/ohioMagi"), dep("/ohioExemptions"))),
    derived("/ohioRetirementIncomeCredit", "Retirement income credit",
            switch((ge(dep("/ohioMagiLessExemptions"), dollar(100000)), dollar(0)),
                   (le(or_zero("/ohioRetirementIncome"), dollar(500)), dollar(0)),
                   (le(or_zero("/ohioRetirementIncome"), dollar(1500)), dollar(25)),
                   (le(or_zero("/ohioRetirementIncome"), dollar(3000)), dollar(50)),
                   (le(or_zero("/ohioRetirementIncome"), dollar(5000)), dollar(80)),
                   (le(or_zero("/ohioRetirementIncome"), dollar(8000)), dollar(130)),
                   ("else", dollar(200))),
            "R.C. 5747.055(B). One credit per return."),
    derived("/ohioHasSenior", "The filer, or either spouse on a joint return, is 65 or older",
            op("Any", dep("/primaryFiler/age65OrOlder"), op("All", dep("/isFilingStatusMFJ"), dep("/secondaryFiler/age65OrOlder")))),
    derived("/ohioSeniorCitizenCredit", "Senior citizen credit",
            switch((op("All", dep("/ohioHasSenior"), lt(dep("/ohioMagiLessExemptions"), dollar(100000))), dollar(50)),
                   ("else", dollar(0))), "R.C. 5747.055(F). $50 per return."),
    derived("/ohioChildCareCredit", "Child care and dependent care credit",
            switch((op("Not", is_true("/cdccHasQualifyingExpenses")), dollar(0)),
                   (lt(dep("/ohioMagi"), dollar(20000)), op("Round", dep("/cdccTotalEligibleCDCCAmount"))),
                   (lt(dep("/ohioMagi"), dollar(40000)), op("Round", rate("25/100", dep("/cdccTotalCredit")))),
                   ("else", dollar(0))),
            "R.C. 5747.054: the federal credit before its tax limit when MAGI is under $20,000; 25 percent of the federal credit under $40,000."),
    derived("/ohioExemptionCredit", "Exemption credit",
            switch((lt(dep("/ohioMagiLessExemptions"), dollar(30000)), op("Multiply", dep("/ohioExemptionCount"), dollar(20))),
                   ("else", dollar(0))), "$20 per exemption when MAGI less exemptions is under $30,000."),
    derived("/ohioFirstCredits", "Credits against line 1, limited to the tax",
            op("LesserOf", dep("/ohioTaxBeforeCredits"),
               op("Add", dep("/ohioRetirementIncomeCredit"), dep("/ohioSeniorCitizenCredit"),
                  dep("/ohioChildCareCredit"), dep("/ohioExemptionCredit")))),
    derived("/ohioTaxLessFirstCredits", "Tax less the first group of credits",
            sub(dep("/ohioTaxBeforeCredits"), dep("/ohioFirstCredits"))),
    derived("/ohioQualifiesForJointFilingCredit", "Joint return, each spouse with qualifying income, MAGI under $500,000",
            op("All", dep("/isFilingStatusMFJ"), lt(dep("/ohioMagi"), dollar(500000)),
               op("Any", is_true("/ohioSpousesEachHaveQualifyingIncome"),
                  op("All", ge(dep("/primaryFilerEmployerIncomeSubtotalBase"), dollar(500)),
                     ge(dep("/secondaryFilerEmployerIncomeSubtotalBase"), dollar(500)))))),
    derived("/ohioJointFilingCredit", "Joint filing credit",
            switch((op("Not", dep("/ohioQualifiesForJointFilingCredit")), dollar(0)),
                   ("else", op("LesserOf", dollar(650), op("Round", op("Multiply", dep("/ohioTaxLessFirstCredits"),
                       switch((le(dep("/ohioMagiLessExemptions"), dollar(25000)), "<Rational>20/100</Rational>"),
                              (le(dep("/ohioMagiLessExemptions"), dollar(50000)), "<Rational>15/100</Rational>"),
                              (le(dep("/ohioMagiLessExemptions"), dollar(75000)), "<Rational>10/100</Rational>"),
                              ("else", "<Rational>5/100</Rational>"))))))),
            "R.C. 5747.05: 20, 15, 10 or 5 percent of the tax after the first credits, at most $650."),
    derived("/ohioEarnedIncomeCredit", "Ohio earned income credit, 30 percent of the federal credit",
            op("Round", rate("30/100", dep("/earnedIncomeCredit"))), "R.C. 5747.71. Not refundable."),
    derived("/ohioSecondCredits", "Credits against the remaining tax, limited to it",
            op("LesserOf", dep("/ohioTaxLessFirstCredits"),
               op("Add", dep("/ohioJointFilingCredit"), dep("/ohioEarnedIncomeCredit"),
                  or_zero("/ohioOtherNonrefundableCredits"), or_zero("/ohioResidentCredit")))),
    derived("/ohioNonrefundableCredits", "Total nonrefundable credits (line 9)",
            op("Add", dep("/ohioFirstCredits"), dep("/ohioSecondCredits"))),
    derived("/ohioTaxAfterCredits", "Tax after nonrefundable credits (line 10)",
            sub(dep("/ohioTaxBeforeCredits"), dep("/ohioNonrefundableCredits"))),
    derived("/ohioTotalTax", "Total Ohio tax liability (line 13)",
            op("Round", op("Add", dep("/ohioTaxAfterCredits"), or_zero("/ohioInterestPenalty"), or_zero("/ohioUseTax")))),
    derived("/ohioTotalPayments", "Total Ohio payments (line 17)",
            op("Round", op("Add", or_zero("/ohioTaxWithheld"), or_zero("/ohioEstimatedPayments"), or_zero("/ohioRefundableCredits")))),
    derived("/ohioTaxDue", "Ohio tax due (line 20)", floor0(sub(dep("/ohioTotalTax"), dep("/ohioTotalPayments")))),
    derived("/ohioOverpayment", "Ohio overpayment (line 23)", floor0(sub(dep("/ohioTotalPayments"), dep("/ohioTotalTax")))),

    # SD 100
    derived("/ohioSchoolDistrictTaxApplies", "The filer owes a school district return",
            is_true("/ohioSchoolDistrictHasIncomeTax")),
    derived("/sd100ModifiedAgi", "SD 100 line 3: modified AGI, not below zero", floor0(dep("/ohioMagi"))),
    derived("/sd100TraditionalBase", "SD 100 line 5: modified AGI less exemptions",
            floor0(sub(dep("/sd100ModifiedAgi"), dep("/ohioExemptions")))),
    derived("/sd100EarnedIncome", "SD 100 line 31: wages plus net earnings from self-employment",
            floor0(op("Add", dep("/employerIncomeSubtotal"),
                      floor0(op("Add", dep("/primaryFilerNetEarningsFromSelfEmployment"),
                                if_joint(dep("/secondaryFilerNetEarningsFromSelfEmployment")))))),
            "R.C. 5748.01(E)(2). A self-employment loss does not reduce wages."),
    derived("/sd100EarnedIncomeBase", "SD 100 line 33: lesser of earned income or modified AGI",
            op("LesserOf", dep("/sd100EarnedIncome"), dep("/sd100ModifiedAgi"))),
    derived("/sd100TaxBase", "Income taxed by the district",
            switch((op("Not", dep("/ohioSchoolDistrictTaxApplies")), dollar(0)),
                   (is_true("/ohioSchoolDistrictUsesEarnedIncomeBase"), dep("/sd100EarnedIncomeBase")),
                   ("else", dep("/sd100TraditionalBase")))),
    derived("/sd100TaxBeforeCredit", "District tax (line 25 or 35)",
            op("Round", op("Divide", op("Dividend", op("Multiply", dep("/sd100TaxBase"), or_zero("/ohioSchoolDistrictRatePercent"))),
                           op("Divisors", "<Int>100</Int>")))),
    derived("/sd100SeniorCitizenCredit", "Senior citizen credit (line 26 or 36)",
            switch((dep("/ohioHasSenior"), op("LesserOf", dollar(50), dep("/sd100TaxBeforeCredit"))), ("else", dollar(0)))),
    derived("/sd100Tax", "School district tax after credits (line 8)",
            sub(dep("/sd100TaxBeforeCredit"), dep("/sd100SeniorCitizenCredit"))),
    derived("/sd100TotalPayments", "School district payments (line 13)",
            op("Round", op("Add", or_zero("/ohioSchoolDistrictTaxWithheld"), or_zero("/ohioSchoolDistrictEstimatedPayments")))),
    derived("/sd100TaxDue", "School district tax due (line 16)", floor0(sub(dep("/sd100Tax"), dep("/sd100TotalPayments")))),
    derived("/sd100Overpayment", "School district overpayment (line 19)", floor0(sub(dep("/sd100TotalPayments"), dep("/sd100Tax")))),
]

OUT.write_text(module(HEADER, f))
print("wrote", OUT)

"""Writes rules/additions-ty2026/selfEmployment.xml. Usage: python tools/gen/self_employment.py"""
from pathlib import Path

from xmlkit import cmp, dep, derived, dollar, if_joint, module, op, or_zero, rate, sub, switch, writable

OUT = Path(__file__).resolve().parents[2] / "rules" / "additions-ty2026" / "selfEmployment.xml"

HEADER = """ Schedule C, Schedule SE and the qualified business income deduction (Form 8995).
     Not part of Direct File; written for Ledgerline.
     Law: IRC 162, 1401, 1402, 164(f), 199A; Rev. Proc. 2025-32 section 4.26; SSA 2026 wage base.
     Narrow on purpose. In scope: a cash-basis sole proprietor who materially participates,
     with expenses entered by Schedule C line. Out of scope, and flagged by
     /selfEmploymentOutOfScope where the rules can see it:
       - depreciation and section 179 (Form 4562), home office (Form 8829), inventory detail
         (Part III; one cost-of-goods figure is accepted), pension and employee benefit plans
       - a net loss overall (at-risk, passive and loss carryforward rules are not built)
       - the optional methods, church employee income, farm income (Schedule F)
       - Additional Medicare Tax (Form 8959) once wages plus net earnings pass the threshold
       - taxable income over the section 199A threshold (Form 8995-A)
       - self-employed health insurance and retirement plan deductions
     Schedule SE lines are rounded to whole dollars, line by line. """

INCOME = [("receipts1099Nec", "Nonemployee compensation reported on Forms 1099-NEC"),
          ("receipts1099K", "Payments reported on Forms 1099-K"),
          ("otherReceipts", "Gross receipts not reported on a 1099")]
# Forms 1099 entered one by one and assigned to a business: (collection, business fact that
# totals them, the fact on the business that lists them, form name, amount box)
FORMS_1099 = [("/form1099Necs", "receipts1099Nec", "form1099NecsOfBusiness", "1099-NEC",
               "Nonemployee compensation (box 1)"),
              ("/form1099Ks", "receipts1099K", "form1099KsOfBusiness", "1099-K",
               "Gross amount of payment card and third party network transactions (box 1a)")]


def if_entered(collection: str, then: str) -> str:
    return switch((op("IsComplete", dep(collection)), then), ("else", dollar(0)))
EXPENSES = [("advertising", "Advertising (line 8)"), ("carAndTruckExpenses", "Car and truck expenses (line 9)"),
            ("commissionsAndFees", "Commissions and fees (line 10)"), ("contractLabor", "Contract labor (line 11)"),
            ("insurance", "Insurance other than health (line 15)"), ("interestPaid", "Interest (line 16)"),
            ("legalAndProfessional", "Legal and professional services (line 17)"),
            ("officeExpense", "Office expense (line 18)"), ("rentOrLease", "Rent or lease (line 20)"),
            ("repairsAndMaintenance", "Repairs and maintenance (line 21)"), ("supplies", "Supplies (line 22)"),
            ("taxesAndLicenses", "Taxes and licenses (line 23)"), ("travel", "Travel (line 24a)"),
            ("deductibleMeals", "Deductible meals, after the 50 percent limit (line 24b)"),
            ("utilities", "Utilities (line 25)"), ("wagesPaid", "Wages paid (line 26)"),
            ("otherExpenses", "Other expenses (line 27a)")]

f = [
    writable("/businesses", "Sole proprietorships (one Schedule C each)", "<Collection />"),
    writable("/businesses/*/filer", "Whose business this is", '<CollectionItem collection="/filers" />'),
    writable("/businesses/*/name", "Business name or description of the activity", "<String />"),
    writable("/businesses/*/principalBusinessCode", "Six-digit principal business code", "<String />",
             '<Limit type="Match">\n  <String>[0-9]{6}</String>\n</Limit>'),
    writable("/businesses/*/materiallyParticipated", "Did the owner materially participate (line G)", "<Boolean />"),
    derived("/businesses/*/notMateriallyParticipating", "The owner did not materially participate",
            op("Not", dep("../materiallyParticipated"))),
    derived("/businesses/*/belongsToPrimaryFiler", "Belongs to the primary filer",
            cmp("Equal", dep("../filer"), dep("/primaryFiler"))),
    derived("/businesses/*/belongsToSecondaryFiler", "Belongs to the secondary filer",
            cmp("Equal", dep("../filer"), dep("/secondaryFiler"))),
    derived("/primaryFilerBusinesses", "Businesses of the primary filer",
            '<Filter path="/businesses">\n  <Dependency path="belongsToPrimaryFiler" />\n</Filter>'),
    derived("/secondaryFilerBusinesses", "Businesses of the secondary filer",
            '<Filter path="/businesses">\n  <Dependency path="belongsToSecondaryFiler" />\n</Filter>'),
]
for coll, total, listing, form, box in FORMS_1099:
    f += [
        writable(coll, f"Forms {form}", "<Collection />"),
        writable(f"{coll}/*/business", f"Business this Form {form} belongs to", '<CollectionItem collection="/businesses" />'),
        writable(f"{coll}/*/payer", "Payer's name", "<String />"),
        writable(f"{coll}/*/payerTin", "Payer's TIN", "<String />",
                 '<Limit type="Match">\n  <String>[0-9]{2}-?[0-9]{7}|[0-9]{3}-?[0-9]{2}-?[0-9]{4}</String>\n</Limit>'),
        writable(f"{coll}/*/writableAmount", box),
        writable(f"{coll}/*/writableFederalWithholding", "Federal income tax withheld (box 4)"),
        derived(f"{coll}/*/amount", box, or_zero("../writableAmount")),
        derived(f"{coll}/*/federalWithholding", "Federal income tax withheld (box 4)",
                or_zero("../writableFederalWithholding")),
        derived(f"/businesses/*/{listing}", f"Forms {form} assigned to this business",
                f'<LinkedItems path="{coll}" link="business" />'),
        derived(f"/businesses/*/{total}", dict(INCOME)[total],
                if_entered(coll, op("CollectionSum", dep(f"../{listing}/*/amount"))),
                f"The total of the Forms {form} entered for this business."),
    ]
f.append(derived("/form1099NecAndKFederalIncomeTaxWithheld", "Federal income tax withheld on Forms 1099-NEC and 1099-K",
                 op("Add", *[if_entered(c, op("CollectionSum", dep(f"{c}/*/federalWithholding")))
                             for c, *_ in FORMS_1099]),
                 "Backup withholding, box 4 of each form. Goes to Form 1040 line 25b."))
for key, name in [INCOME[2]] + [("returnsAndAllowances", "Returns and allowances (line 2)"),
                           ("costOfGoodsSold", "Cost of goods sold (line 4)"),
                           ("otherBusinessIncome", "Other business income (line 6)")] + EXPENSES:
    f.append(writable(f"/businesses/*/{key}", name))
f += [
    derived("/businesses/*/grossReceipts", "Gross receipts (line 1)",
            op("Add", dep("../receipts1099Nec"), dep("../receipts1099K"), or_zero("../otherReceipts"))),
    derived("/businesses/*/grossIncome", "Gross income (line 7)",
            op("Add", sub(dep("../grossReceipts"), or_zero("../returnsAndAllowances"), or_zero("../costOfGoodsSold")),
               or_zero("../otherBusinessIncome"))),
    derived("/businesses/*/totalExpenses", "Total expenses (line 28)",
            op("Add", *[or_zero(f"../{k}") for k, _ in EXPENSES])),
    derived("/businesses/*/netProfit", "Net profit or loss (line 31)",
            op("Round", sub(dep("../grossIncome"), dep("../totalExpenses")))),
    derived("/hasBusinesses", "The return has at least one Schedule C",
            switch((op("IsComplete", dep("/businesses")),
                    cmp("GreaterThan", op("CollectionSize", dep("/businesses")), "<Int>0</Int>")),
                   ("else", "<False />"))),
]

for who, label, w2s in (("primaryFiler", "Primary filer", "/primaryFilerW2s"),
                        ("secondaryFiler", "Secondary filer", "/secondaryFilerW2s")):
    p = f"/{who}"
    f += [
        derived(f"{p}NetProfit", f"{label}: net profit from all businesses (Schedule SE line 2)",
                switch((dep("/hasBusinesses"), op("CollectionSum", dep(f"{p}Businesses/*/netProfit"))),
                       ("else", dollar(0)))),
        derived(f"{p}NetEarningsFromSelfEmployment", f"{label}: net earnings from self-employment (line 4a)",
                switch((cmp("GreaterThan", dep(f"{p}NetProfit"), dollar(0)),
                        op("Round", rate("9235/10000", dep(f"{p}NetProfit")))),
                       ("else", dep(f"{p}NetProfit"))),
                "92.35 percent of net profit; a loss is carried as is."),
        derived(f"{p}OwesSelfEmploymentTax", f"{label}: net earnings are $400 or more",
                cmp("GreaterThanOrEqual", dep(f"{p}NetEarningsFromSelfEmployment"), dollar(400))),
        derived(f"{p}SocialSecurityWagesAndTips", f"{label}: Social Security wages and tips from Forms W-2 (line 8a)",
                switch((op("IsComplete", dep("/formW2s")),
                        op("Add", op("CollectionSum", dep(f"{w2s}/*/oasdiWages")),
                           op("CollectionSum", dep(f"{w2s}/*/oasdiTips")))),
                       ("else", dollar(0)))),
        derived(f"{p}SelfEmploymentSocialSecurityBase", f"{label}: earnings subject to the Social Security part",
                op("LesserOf", dep(f"{p}NetEarningsFromSelfEmployment"),
                   op("GreaterOf", dollar(0), sub(dep("/maxOasdiWagesOnMultipleW2sForOnePerson"),
                                                  dep(f"{p}SocialSecurityWagesAndTips")))),
                "Line 6 limited by line 9: the wage base less Social Security wages already taxed."),
        derived(f"{p}SelfEmploymentSocialSecurityTax", f"{label}: Social Security part, 12.4 percent (line 10)",
                op("Round", rate("124/1000", dep(f"{p}SelfEmploymentSocialSecurityBase")))),
        derived(f"{p}SelfEmploymentMedicareTax", f"{label}: Medicare part, 2.9 percent (line 11)",
                op("Round", rate("29/1000", dep(f"{p}NetEarningsFromSelfEmployment")))),
        derived(f"{p}SelfEmploymentTax", f"{label}: self-employment tax (line 12)",
                switch((dep(f"{p}OwesSelfEmploymentTax"),
                        op("Add", dep(f"{p}SelfEmploymentSocialSecurityTax"), dep(f"{p}SelfEmploymentMedicareTax"))),
                       ("else", dollar(0)))),
        derived(f"{p}DeductibleSelfEmploymentTax", f"{label}: deduction for half of self-employment tax (line 13)",
                op("Round", rate("1/2", dep(f"{p}SelfEmploymentTax")))),
        derived(f"{p}SelfEmploymentEarnedIncome", f"{label}: earned income from self-employment",
                sub(dep(f"{p}NetProfit"), dep(f"{p}DeductibleSelfEmploymentTax")),
                "Net profit less the deductible half of self-employment tax. Used for the earned income "
                "credit, child tax credit, dependent care credit and a dependent's standard deduction."),
        derived(f"{p}EarnedIncomeBase", f"{label}: wages plus self-employment earned income",
                op("GreaterOf", dollar(0), op("Add", dep(f"{p}EmployerIncomeSubtotalBase"),
                                             dep(f"{p}SelfEmploymentEarnedIncome")))),
    ]


def both(suffix: str) -> str:
    return op("Add", dep(f"/primaryFiler{suffix}"), if_joint(dep(f"/secondaryFiler{suffix}")))


THRESHOLD_8959 = switch((dep("/isFilingStatusMFJ"), dollar(250000)), (dep("/isFilingStatusMFS"), dollar(125000)),
                        ("else", dollar(200000)))
THRESHOLD_QBI = switch((dep("/isFilingStatusMFJ"), dollar(403500)), (dep("/isFilingStatusMFS"), dollar(201775)),
                       ("else", dollar(201750)))
f += [
    derived("/businessIncome", "Business income or loss (Schedule 1 line 3)", both("NetProfit"),
            extra='<Export downstreamFacts="true" />'),
    derived("/selfEmploymentTax", "Self-employment tax (Schedule 2 line 4)", both("SelfEmploymentTax"),
            extra='<Export downstreamFacts="true" />'),
    derived("/deductibleSelfEmploymentTax", "Deductible part of self-employment tax (Schedule 1 line 15)",
            both("DeductibleSelfEmploymentTax")),
    derived("/selfEmploymentEarnedIncome", "Earned income from self-employment, whole return",
            both("SelfEmploymentEarnedIncome")),
    derived("/earnedIncomeSubtotal", "Wages plus self-employment earned income, not below zero",
            op("GreaterOf", dollar(0), op("Add", dep("/employerIncomeSubtotal"), dep("/selfEmploymentEarnedIncome"))),
            "Replaces wages alone wherever Direct File used wages as earned income."),
    derived("/qualifiedBusinessIncome", "Qualified business income (Form 8995)",
            sub(dep("/businessIncome"), dep("/deductibleSelfEmploymentTax")),
            "Net profit less the deductible half of self-employment tax. Treas. Reg. 1.199A-3(b)(1)(vi)."),
    derived("/taxableIncomeBeforeQbiDeduction", "Taxable income before the qualified business income deduction",
            op("GreaterOf", dollar(0), sub(dep("/agi"), dep("/standardOrItemizedDeductions"),
                                          dep("/schedule1ATotalDeductions"),
                                          dep("/charitableDeductionForNonItemizers")))),
    derived("/qualifiedBusinessIncomeDeductionBeforeMinimum", "20 percent limit (Form 8995 lines 5 to 15)",
            op("Round", op("LesserOf",
                           op("Add", rate("20/100", op("GreaterOf", dollar(0), dep("/qualifiedBusinessIncome"))),
                              rate("20/100", dep("/section199ADividends"))),
                           rate("20/100", op("GreaterOf", dollar(0),
                                             sub(dep("/taxableIncomeBeforeQbiDeduction"), dep("/totalQualifiedDividends"),
                                                 dep("/netCapitalGainForTax")))))),
            "20 percent of qualified business income plus 20 percent of section 199A (REIT) dividends, "
            "limited to 20 percent of taxable income less net capital gain."),
    derived("/selfEmploymentNeedsForm8959", "Additional Medicare Tax may apply (not supported)",
            cmp("GreaterThan", op("Add", dep("/employerIncomeSubtotal"),
                                  op("GreaterOf", dollar(0), both("NetEarningsFromSelfEmployment"))), THRESHOLD_8959)),
    derived("/selfEmploymentOverQbiThreshold", "Taxable income is over the section 199A threshold (not supported)",
            op("All", op("Any", dep("/hasBusinesses"), cmp("GreaterThan", dep("/section199ADividends"), dollar(0))),
               cmp("GreaterThan", dep("/taxableIncomeBeforeQbiDeduction"), THRESHOLD_QBI)),
            "Rev. Proc. 2025-32 section 4.26."),
    derived("/selfEmploymentHasLoss", "A filer has an overall business loss (not supported)",
            op("Any", cmp("LessThan", dep("/primaryFilerNetProfit"), dollar(0)),
               op("All", dep("/isFilingStatusMFJ"), cmp("LessThan", dep("/secondaryFilerNetProfit"), dollar(0))))),
    derived("/selfEmploymentNotMateriallyParticipating", "A business without material participation (not supported)",
            switch((dep("/hasBusinesses"),
                    cmp("GreaterThan", op("Count", dep("/businesses/*/notMateriallyParticipating")), "<Int>0</Int>")),
                   ("else", "<False />"))),
    derived("/selfEmploymentOutOfScope", "This return's self-employment facts are outside what the software supports",
            op("Any", dep("/selfEmploymentNeedsForm8959"), dep("/selfEmploymentOverQbiThreshold"),
               dep("/selfEmploymentHasLoss"), dep("/selfEmploymentNotMateriallyParticipating"))),
]

OUT.write_text(module(HEADER, f))
print("wrote", OUT)

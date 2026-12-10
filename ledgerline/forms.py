"""A line-by-line view of the forms a return produces, for review and for copying onto paper
forms. Line numbers follow the 2025 federal forms and the draft 2026 Ohio booklet; check them
against the final 2026 forms before relying on them. This is a worksheet, not a substitute form:
it must not be mailed to the IRS or Ohio.
"""
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from .factgraph import Coll, Graph


@dataclass(frozen=True)
class Form:
    key: str
    title: str
    lines: tuple[tuple[str, str, str], ...]   # (line number, description, fact)
    when: tuple[str, str] | None = None        # (fact, "true" | "nonzero" | "any"); None means always
    each: str = ""                             # one copy per item of this collection; facts are then relative
    item_title: str = ""                       # relative fact naming each copy
    note: str = ""


FORMS = (
    Form("1040", "Form 1040", (
        ("", "Filing status", "/filingStatus"),
        ("1a", "Wages from Forms W-2, box 1", "/wages"),
        ("1z", "Total of lines 1a through 1h", "/employerIncomeSubtotal"),
        ("2a", "Tax-exempt interest", "/taxExemptInterest"),
        ("2b", "Taxable interest", "/interestIncome"),
        ("3a", "Qualified dividends", "/qualifiedDividends"),
        ("3b", "Ordinary dividends", "/ordinaryDividends"),
        ("4a", "IRA distributions", "/iraDistributions"),
        ("4b", "IRA distributions, taxable amount", "/taxableIraDistributions"),
        ("5a", "Pensions and annuities", "/pensionsAndAnnuities"),
        ("5b", "Pensions and annuities, taxable amount", "/taxablePensionsAndAnnuities"),
        ("6a", "Social Security benefits", "/socialSecurityBenefits"),
        ("6b", "Social Security benefits, taxable amount", "/taxableSocialSecurityBenefits"),
        ("7", "Capital gain or loss", "/capitalGainsOrLosses"),
        ("8", "Additional income from Schedule 1", "/otherIncome"),
        ("9", "Total income", "/totalIncome"),
        ("10", "Adjustments to income from Schedule 1", "/adjustmentsToIncome"),
        ("11", "Adjusted gross income", "/agi"),
        ("12", "Standard deduction or itemized deductions", "/standardOrItemizedDeductions"),
        ("13a", "Qualified business income deduction", "/qualifiedBusinessIncomeDeduction"),
        ("13b", "Additional deductions from Schedule 1-A", "/schedule1ATotalDeductions"),
        ("", "Charitable deduction for non-itemizers (line number to confirm on the 2026 form)",
         "/charitableDeductionForNonItemizers"),
        ("14", "Total deductions", "/totalDeductions"),
        ("15", "Taxable income", "/taxableIncome"),
        ("16", "Tax", "/tentativeTaxFromTaxableIncome"),
        ("18", "Tax plus Schedule 2 line 3", "/totalTentativeTax"),
        ("19", "Child tax credit or credit for other dependents", "/totalCtcAndOdc"),
        ("20", "Credits from Schedule 3", "/line8OfSchedule3"),
        ("21", "Total nonrefundable credits", "/nonRefundableCredits"),
        ("22", "Tax less credits", "/taxLessNonRefundableCredits"),
        ("23", "Other taxes from Schedule 2", "/line21OfSchedule2"),
        ("24", "Total tax", "/totalTax"),
        ("25a", "Federal income tax withheld, Forms W-2", "/formW2Withholding"),
        ("25b", "Federal income tax withheld, Forms 1099", "/form1099Withholding"),
        ("25d", "Total federal income tax withheld", "/totalWithholding"),
        ("26", "Estimated tax payments", "/estimatedTaxPaymentWritable"),
        ("27", "Earned income credit", "/earnedIncomeCredit"),
        ("28", "Additional child tax credit", "/additionalCtc"),
        ("29", "American opportunity credit, refundable part", "/refundableAmericanOpportunityCredit"),
        ("32", "Total other payments and refundable credits", "/totalOtherPaymentsRefundableCredits"),
        ("33", "Total payments", "/totalPayments"),
        ("34", "Overpayment", "/overpayment"),
        ("37", "Amount you owe", "/balanceDue"),
    )),
    Form("w2", "Form W-2", (
        ("c", "Employer", "employerName"),
        ("1", "Wages", "wages"),
        ("2", "Federal income tax withheld", "federalWithholding"),
        ("3", "Social Security wages", "oasdiWages"),
        ("4", "Social Security tax withheld", "oasdiWithholding"),
        ("5", "Medicare wages", "medicareWages"),
        ("6", "Medicare tax withheld", "medicareWithholding"),
        ("16", "State wages", "stateWages"),
        ("17", "State income tax", "stateWithholding"),
    ), each="/formW2s", item_title="employerName"),
    Form("schedule1", "Schedule 1", (
        ("3", "Business income or loss", "/businessIncome"),
        ("7", "Unemployment compensation", "/unemploymentCompensation"),
        ("10", "Total additional income", "/otherIncome"),
        ("11", "Educator expenses", "/educatorExpensesAdjustment"),
        ("13", "Health savings account deduction", "/hsaTotalDeductibleAmount"),
        ("15", "Deductible part of self-employment tax", "/deductibleSelfEmploymentTax"),
        ("21", "Student loan interest deduction", "/studentLoanInterestAdjustmentAmount"),
        ("26", "Total adjustments to income", "/adjustmentsToIncome"),
    ), when=("/requiresSchedule1", "true")),
    Form("schedule1a", "Schedule 1-A", (
        ("", "Modified adjusted gross income", "/schedule1AMagi"),
        ("", "Qualified tips entered", "/qualifiedTipsTotal"),
        ("", "Deduction for qualified tips", "/qualifiedTipsDeduction"),
        ("", "Qualified overtime entered", "/qualifiedOvertimeTotal"),
        ("", "Deduction for qualified overtime", "/qualifiedOvertimeDeduction"),
        ("", "Qualified vehicle loan interest", "/carLoanInterestTotal"),
        ("", "Deduction for vehicle loan interest", "/carLoanInterestDeduction"),
        ("", "Enhanced deduction for seniors", "/seniorDeduction"),
        ("", "Total additional deductions (to Form 1040 line 13b)", "/schedule1ATotalDeductions"),
    ), when=("/schedule1ATotalDeductions", "nonzero"),
        note="Line numbers are left off until the final 2026 Schedule 1-A is checked."),
    Form("schedule2", "Schedule 2", (
        ("4", "Self-employment tax", "/selfEmploymentTax"),
        ("21", "Total other taxes", "/line21OfSchedule2"),
    ), when=("/line21OfSchedule2", "nonzero")),
    Form("schedule3", "Schedule 3", (
        ("2", "Credit for child and dependent care expenses", "/cdccTotalCredit"),
        ("3", "Education credits", "/nonrefundableEducationCredits"),
        ("8", "Total nonrefundable credits", "/line8OfSchedule3"),
    ), when=("/line8OfSchedule3", "nonzero")),
    Form("scheduleb", "Schedule B, Part II (ordinary dividends)", (
        ("5", "Payer", "payer"),
        ("5", "Ordinary dividends", "ordinaryDividends"),
    ), when=("/scheduleBRequiredForDividends", "true"), each="/form1099Divs", item_title="payer",
         note="Line 6, the total, is Form 1040 line 3b."),
    Form("8949", "Form 8949 (one row per sale)", (
        ("", "Short-term or long-term", "term"),
        ("", "Basis reported to the IRS", "basisReporting"),
        ("a", "Description of property", "description"),
        ("b", "Date acquired", "dateAcquired"),
        ("c", "Date sold", "dateSold"),
        ("d", "Proceeds", "writableProceeds"),
        ("e", "Cost or other basis", "writableCostBasis"),
        ("g", "Adjustment", "writableAdjustment"),
        ("h", "Gain or loss", "gainOrLoss"),
    ), each="/capitalSales", item_title="description"),
    Form("scheduled", "Schedule D", (
        ("6", "Short-term capital loss carryover", "/shortTermCapitalLossCarryover"),
        ("7", "Net short-term capital gain or loss", "/netShortTermCapitalGainOrLoss"),
        ("13", "Capital gain distributions", "/capitalGainDistributions"),
        ("14", "Long-term capital loss carryover", "/longTermCapitalLossCarryover"),
        ("15", "Net long-term capital gain or loss", "/netLongTermCapitalGainOrLoss"),
        ("16", "Combined gain or loss", "/scheduleDNetGainOrLoss"),
        ("21", "Gain, or loss allowed this year (to Form 1040 line 7)", "/netCapitalGainOrDeductibleLoss"),
    ), when=("/scheduleDRequired", "true"),
         note="The loss carryover to next year is not worked out here."),
    Form("qdcg", "Qualified Dividends and Capital Gain Tax Worksheet", (
        ("1", "Taxable income", "/taxableIncome"),
        ("2", "Qualified dividends", "/totalQualifiedDividends"),
        ("3", "Net capital gain", "/netCapitalGainForTax"),
        ("4", "Lines 2 and 3", "/qdcgPreferentialIncome"),
        ("5", "Line 1 less line 4", "/qdcgOrdinaryIncome"),
        ("9", "Taxed at 0 percent", "/qdcgAmountAtZeroRate"),
        ("17", "Taxed at 15 percent", "/qdcgAmountAt15PercentRate"),
        ("20", "Taxed at 20 percent", "/qdcgAmountAt20PercentRate"),
        ("22", "Tax on line 5", "/taxOnQdcgOrdinaryIncome"),
        ("23", "Tax from this worksheet", "/qdcgWorksheetTax"),
        ("24", "Tax on line 1 without the worksheet", "/regularTaxOnTaxableIncome"),
        ("25", "Tax (to Form 1040 line 16)", "/tentativeTaxFromTaxableIncome"),
    ), when=("/usesQdcgWorksheet", "true")),
    Form("schedulec", "Schedule C", (
        ("A", "Business or activity", "name"),
        ("B", "Principal business code", "principalBusinessCode"),
        ("G", "Materially participated", "materiallyParticipated"),
        ("", "From Forms 1099-NEC", "receipts1099Nec"),
        ("", "From Forms 1099-K", "receipts1099K"),
        ("1", "Gross receipts", "grossReceipts"),
        ("2", "Returns and allowances", "returnsAndAllowances"),
        ("4", "Cost of goods sold", "costOfGoodsSold"),
        ("6", "Other income", "otherBusinessIncome"),
        ("7", "Gross income", "grossIncome"),
        ("8", "Advertising", "advertising"),
        ("9", "Car and truck expenses", "carAndTruckExpenses"),
        ("10", "Commissions and fees", "commissionsAndFees"),
        ("11", "Contract labor", "contractLabor"),
        ("15", "Insurance other than health", "insurance"),
        ("16", "Interest", "interestPaid"),
        ("17", "Legal and professional services", "legalAndProfessional"),
        ("18", "Office expense", "officeExpense"),
        ("20", "Rent or lease", "rentOrLease"),
        ("21", "Repairs and maintenance", "repairsAndMaintenance"),
        ("22", "Supplies", "supplies"),
        ("23", "Taxes and licenses", "taxesAndLicenses"),
        ("24a", "Travel", "travel"),
        ("24b", "Deductible meals", "deductibleMeals"),
        ("25", "Utilities", "utilities"),
        ("26", "Wages", "wagesPaid"),
        ("27a", "Other expenses", "otherExpenses"),
        ("28", "Total expenses", "totalExpenses"),
        ("31", "Net profit or loss", "netProfit"),
    ), each="/businesses", item_title="name"),
    Form("schedulese-primary", "Schedule SE, primary filer", (
        ("2", "Net profit from Schedule C", "/primaryFilerNetProfit"),
        ("4a", "Net earnings from self-employment", "/primaryFilerNetEarningsFromSelfEmployment"),
        ("8a", "Social Security wages and tips from Forms W-2", "/primaryFilerSocialSecurityWagesAndTips"),
        ("10", "Social Security part", "/primaryFilerSelfEmploymentSocialSecurityTax"),
        ("11", "Medicare part", "/primaryFilerSelfEmploymentMedicareTax"),
        ("12", "Self-employment tax", "/primaryFilerSelfEmploymentTax"),
        ("13", "Deduction for half of self-employment tax", "/primaryFilerDeductibleSelfEmploymentTax"),
    ), when=("/primaryFilerOwesSelfEmploymentTax", "true")),
    Form("schedulese-secondary", "Schedule SE, spouse", (
        ("2", "Net profit from Schedule C", "/secondaryFilerNetProfit"),
        ("4a", "Net earnings from self-employment", "/secondaryFilerNetEarningsFromSelfEmployment"),
        ("8a", "Social Security wages and tips from Forms W-2", "/secondaryFilerSocialSecurityWagesAndTips"),
        ("10", "Social Security part", "/secondaryFilerSelfEmploymentSocialSecurityTax"),
        ("11", "Medicare part", "/secondaryFilerSelfEmploymentMedicareTax"),
        ("12", "Self-employment tax", "/secondaryFilerSelfEmploymentTax"),
        ("13", "Deduction for half of self-employment tax", "/secondaryFilerDeductibleSelfEmploymentTax"),
    ), when=("/secondaryFilerOwesSelfEmploymentTax", "true")),
    Form("8863", "Form 8863", (
        ("1", "Tentative American opportunity credit", "/tentativeAmericanOpportunityCredit"),
        ("7", "American opportunity credit after the income limit", "/americanOpportunityCreditAfterPhaseout"),
        ("8", "Refundable American opportunity credit", "/refundableAmericanOpportunityCredit"),
        ("12", "Tentative lifetime learning credit", "/tentativeLifetimeLearningCredit"),
        ("18", "Lifetime learning credit after the income limit", "/lifetimeLearningCreditAfterPhaseout"),
        ("19", "Nonrefundable education credits", "/nonrefundableEducationCredits"),
    ), when=("/hasStudents", "true")),
    Form("8962", "Form 8962", (
        ("1", "Tax family size", "/taxFamilySize"),
        ("3", "Household income", "/householdIncome"),
        ("4", "Federal poverty line", "/federalPovertyLevelThreshold"),
        ("5", "Household income as a percentage of the poverty line", "/householdIncomeAsPercent"),
        ("7", "Applicable figure", "/formattedApplicableFigure"),
        ("8a", "Annual contribution amount", "/ptcAnnualContributionAmount"),
        ("24", "Total premium tax credit", "/totalPtcAmountAllowed"),
        ("25", "Advance payment of the credit", "/totalAptcAmountTaken"),
        ("26", "Net premium tax credit", "/netPtcAmountWhenZeroOrPositive"),
        ("27", "Excess advance payment, repaid in full for 2026", "/netPtcAmountWhenNegative"),
    ), when=("/1095As", "any"), note="From the IRS draft 2026 form and instructions."),
    Form("8879", "Form 8879", (
        ("1", "Adjusted gross income", "/form8879Line1"),
        ("2", "Total tax", "/form8879Line2"),
        ("3", "Federal income tax withheld", "/form8879Line3"),
        ("4", "Amount to be refunded", "/form8879Line4"),
        ("5", "Amount owed", "/form8879Line5"),
    )),
    Form("it1040", "Ohio IT 1040", (
        ("1", "Federal adjusted gross income", "/agi"),
        ("2a", "Additions", "/ohioAdditions"),
        ("2b", "Deductions", "/ohioDeductions"),
        ("3", "Ohio adjusted gross income", "/ohioAgi"),
        ("4", "Exemption amount", "/ohioExemptions"),
        ("5", "Ohio income tax base", "/ohioIncomeTaxBase"),
        ("6", "Taxable business income", "/ohioTaxableBusinessIncome"),
        ("7", "Taxable nonbusiness income", "/ohioTaxableNonbusinessIncome"),
        ("8a", "Nonbusiness income tax", "/ohioNonbusinessTax"),
        ("8b", "Business income tax", "/ohioBusinessTax"),
        ("8c", "Income tax before credits", "/ohioTaxBeforeCredits"),
        ("9", "Nonrefundable credits", "/ohioNonrefundableCredits"),
        ("10", "Tax after nonrefundable credits", "/ohioTaxAfterCredits"),
        ("13", "Total Ohio tax liability", "/ohioTotalTax"),
        ("14", "Ohio income tax withheld", "/ohioTaxWithheld"),
        ("17", "Total Ohio payments", "/ohioTotalPayments"),
        ("20", "Tax due", "/ohioTaxDue"),
        ("23", "Overpayment", "/ohioOverpayment"),
    ), note="From the draft 2026 Ohio booklet."),
    Form("sd100", "Ohio SD 100", (
        ("", "School district number", "/ohioSchoolDistrictNumber"),
        ("", "District tax rate, percent", "/ohioSchoolDistrictRatePercent"),
        ("", "Income taxed by the district", "/sd100TaxBase"),
        ("", "District tax before credit", "/sd100TaxBeforeCredit"),
        ("8", "School district tax after credits", "/sd100Tax"),
        ("13", "School district payments", "/sd100TotalPayments"),
        ("16", "Tax due", "/sd100TaxDue"),
        ("19", "Overpayment", "/sd100Overpayment"),
    ), when=("/ohioSchoolDistrictTaxApplies", "true"), note="From the draft 2026 Ohio booklet."),
)


def _show(r: Any) -> tuple[str, bool]:
    """(text, known)"""
    if r is None or not (r.complete and r.has_value):
        return "needs answers", False
    v = r.value
    if isinstance(v, bool):
        return ("Yes" if v else "No"), True
    if isinstance(v, Decimal):
        return (f"{v:,.2f}" if v != v.to_integral_value() else f"{v:,.0f}"), True
    if isinstance(v, int):
        return str(v), True
    return str(v), True


def _result(graph: Graph, path: str):
    try:
        return graph.result(path)
    except Exception:
        return None


def _passes(graph: Graph, when: tuple[str, str] | None) -> bool:
    if when is None:
        return True
    r = _result(graph, when[0])
    if r is None or not r.has_value:
        return False
    v = r.value
    if when[1] == "true":
        return v is True
    if when[1] == "nonzero":
        return isinstance(v, (int, Decimal)) and not isinstance(v, bool) and v != 0
    return bool(v.ids) if isinstance(v, Coll) else bool(v)


def render(graph: Graph, skip_blank: bool = True) -> list[dict]:
    """The forms this return produces: [{"title", "note", "lines": [{"line", "label", "value", "known"}]}].
    Zero and unentered lines are dropped when `skip_blank`, except unknown ones, which always show."""
    out = []
    for form in FORMS:
        if not _passes(graph, form.when):
            continue
        bases = [""]
        if form.each:
            members = graph._values.get(form.each)
            bases = [f"{form.each}/#{i}/" for i in (members.ids if isinstance(members, Coll) else ())]
        for n, base in enumerate(bases, 1):
            lines = []
            for number, label, fact in form.lines:
                path = base + fact if form.each else fact
                r = _result(graph, path)
                text, known = _show(r)
                fact_def = graph.dictionary.facts.get(f"{form.each}/*/{fact}" if form.each else fact)
                entered_by_hand = fact_def is not None and fact_def.writable is not None
                if skip_blank and not known and (form.each or entered_by_hand) and path not in graph._values:
                    continue                      # an optional entry nobody filled in
                if skip_blank and known and isinstance(r.value, (int, Decimal)) and not isinstance(r.value, bool) \
                        and r.value == 0:
                    continue
                lines.append({"line": number, "label": label, "value": text, "known": known, "fact": path})
            title = form.title
            if form.each:
                name, known = _show(_result(graph, base + form.item_title)) if form.item_title else ("", False)
                title = f"{form.title}: {name}" if known else f"{form.title} ({n})"
            out.append({"key": form.key, "title": title, "note": form.note, "lines": lines})
    return out


def check_facts(dictionary) -> list[str]:
    """Facts named here that the rules do not have."""
    bad = []
    for form in FORMS:
        for _, _, fact in form.lines:
            path = f"{form.each}/*/{fact}" if form.each else fact
            if path not in dictionary.facts:
                bad.append(f"{form.title}: {path}")
        if form.when and form.when[0] not in dictionary.facts:
            bad.append(f"{form.title}: {form.when[0]}")
    return bad

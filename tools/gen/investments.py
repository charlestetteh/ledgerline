"""Writes rules/additions-ty2026/investments.xml. Usage: python tools/gen/investments.py"""
from pathlib import Path

from xmlkit import cmp, dep, derived, dollar, fact, module, op, or_zero, rate, sub, switch, writable

OUT = Path(__file__).resolve().parents[2] / "rules" / "additions-ty2026" / "investments.xml"

HEADER = """ Form 1099-DIV, sales of capital assets (Form 1099-B, Form 8949, Schedule D) and the
     Qualified Dividends and Capital Gain Tax Worksheet. Not part of Direct File; written for Ledgerline.
     Law: IRC 1(h), 1(j)(5), 1211(b), 1212(b), 1222; Rev. Proc. 2025-32 section 4.03.
     In scope: ordinary and qualified dividends, capital gain distributions, exempt-interest
     dividends, section 199A dividends, sales entered row by row (or as a broker's totals for one
     Form 8949 category), loss carryovers brought in from last year, the $3,000 loss limit.
     Out of scope, and flagged by /investmentsOutOfScope where the rules can see it:
       - unrecaptured section 1250 gain, section 1202 gain, collectibles (Schedule D Tax Worksheet)
       - the net investment income tax (Form 8960) once AGI passes its threshold
     Not computed at all: the foreign tax credit (/foreignTaxPaidNotClaimed says when tax was
     entered), the alternative minimum tax, the capital loss carryover to next year, wash sales
     beyond the adjustment the broker reports, sales of a home, installment sales, Form 4797. """

DIV = "/form1099Divs"
SALES = "/capitalSales"
DIV_BOXES = [("OrdinaryDividends", "Total ordinary dividends (box 1a)"),
             ("QualifiedDividends", "Qualified dividends (box 1b)"),
             ("CapitalGainDistributions", "Total capital gain distributions (box 2a)"),
             ("Unrecaptured1250Gain", "Unrecaptured section 1250 gain (box 2b)"),
             ("Section1202Gain", "Section 1202 gain (box 2c)"),
             ("CollectiblesGain", "Collectibles (28%) gain (box 2d)"),
             ("NondividendDistributions", "Nondividend distributions (box 3)"),
             ("FederalWithholding", "Federal income tax withheld (box 4)"),
             ("Section199ADividends", "Section 199A dividends (box 5)"),
             ("ForeignTaxPaid", "Foreign tax paid (box 7)"),
             ("ExemptInterestDividends", "Exempt-interest dividends (box 12)")]


def lower(key: str) -> str:
    return key[:1].lower() + key[1:]


def if_entered(collection: str, then: str) -> str:
    return switch((op("IsComplete", dep(collection)), then), ("else", dollar(0)))


def total(collection: str, key: str) -> str:
    return if_entered(collection, op("CollectionSum", dep(f"{collection}/*/{key}")))


def by_status(joint, separate, head, other) -> str:
    return switch((op("Any", dep("/isFilingStatusMFJ"), dep("/isFilingStatusQSS")), dollar(joint)),
                  (dep("/isFilingStatusMFS"), dollar(separate)), (dep("/isFilingStatusHOH"), dollar(head)),
                  ("else", dollar(other)))


def free_dollar(path: str, name: str, description: str = "") -> str:
    """A dollar entry that may be negative."""
    return fact(path, name, op("Writable", "<Dollar />"), description)


PAYER_TIN = '<Limit type="Match">\n  <String>[0-9]{2}-?[0-9]{7}|[0-9]{3}-?[0-9]{2}-?[0-9]{4}</String>\n</Limit>'
f = [
    # ---------------------------------------------------------------- Form 1099-DIV
    writable(DIV, "Forms 1099-DIV", "<Collection />"),
    writable(f"{DIV}/*/filer", "Recipient", '<CollectionItem collection="/filers" />'),
    writable(f"{DIV}/*/payer", "Payer's name", "<String />"),
    writable(f"{DIV}/*/payerTin", "Payer's TIN", "<String />", PAYER_TIN),
]
for key, name in DIV_BOXES:
    f += [writable(f"{DIV}/*/writable{key}", name),
          derived(f"{DIV}/*/{lower(key)}", name, or_zero(f"../writable{key}"))]
f += [
    derived("/hasForm1099Divs", "The return has at least one Form 1099-DIV",
            switch((op("IsComplete", dep(DIV)), cmp("GreaterThan", op("CollectionSize", dep(DIV)), "<Int>0</Int>")),
                   ("else", "<False />"))),
    derived("/totalOrdinaryDividends", "Ordinary dividends (Form 1040 line 3b)",
            op("Round", total(DIV, "ordinaryDividends"))),
    derived("/totalQualifiedDividends", "Qualified dividends (Form 1040 line 3a)",
            op("Round", total(DIV, "qualifiedDividends"))),
    derived("/capitalGainDistributions", "Capital gain distributions (Schedule D line 13)",
            op("Round", total(DIV, "capitalGainDistributions"))),
    derived("/exemptInterestDividends", "Exempt-interest dividends (included on Form 1040 line 2a)",
            op("Round", total(DIV, "exemptInterestDividends"))),
    derived("/section199ADividends", "Section 199A dividends (Form 8995 line 6)",
            op("Round", total(DIV, "section199ADividends"))),
    derived("/foreignTaxPaid", "Foreign tax paid, from Forms 1099-DIV box 7", total(DIV, "foreignTaxPaid")),
    derived("/scheduleBRequiredForDividends", "Ordinary dividends are over $1,500, so Schedule B Part II is required",
            cmp("GreaterThan", dep("/totalOrdinaryDividends"), dollar(1500))),

    # ---------------------------------------------------------------- sales (Form 8949 rows)
    derived("/capitalSaleTermOptions", "How long the asset was held",
            op("EnumOptions", "<String>shortTerm</String>", "<String>longTerm</String>")),
    derived("/capitalSaleBasisReportingOptions", "Form 8949 category",
            op("EnumOptions", "<String>basisReportedToIrs</String>", "<String>basisNotReportedToIrs</String>",
               "<String>noForm1099B</String>")),
    writable(SALES, "Sales of stocks and other capital assets", "<Collection />"),
    writable(f"{SALES}/*/filer", "Whose sale this is", '<CollectionItem collection="/filers" />'),
    writable(f"{SALES}/*/broker", "Broker or payer on Form 1099-B", "<String />"),
    writable(f"{SALES}/*/description", "Description of property (box 1a)", "<String />"),
    writable(f"{SALES}/*/dateAcquired", "Date acquired, or VARIOUS (box 1b)", "<String />"),
    writable(f"{SALES}/*/dateSold", "Date sold, or VARIOUS (box 1c)", "<String />"),
    writable(f"{SALES}/*/term", "Short-term (held one year or less) or long-term (box 2)",
             '<Enum optionsPath="/capitalSaleTermOptions" />'),
    writable(f"{SALES}/*/basisReporting", "Was the basis reported to the IRS (boxes 12 and Form 8949 category)",
             '<Enum optionsPath="/capitalSaleBasisReportingOptions" />'),
    writable(f"{SALES}/*/writableProceeds", "Proceeds (box 1d)"),
    writable(f"{SALES}/*/writableCostBasis", "Cost or other basis (box 1e)"),
    free_dollar(f"{SALES}/*/writableAdjustment", "Adjustment to gain or loss (Form 8949 column g)",
                "A disallowed wash sale loss (box 1g) is a positive amount. Leave empty when there is none."),
    writable(f"{SALES}/*/writableFederalWithholding", "Federal income tax withheld (box 4)"),
    derived(f"{SALES}/*/federalWithholding", "Federal income tax withheld (box 4)",
            or_zero("../writableFederalWithholding")),
    derived(f"{SALES}/*/gainOrLoss", "Gain or loss (Form 8949 column h)",
            op("Add", sub(dep("../writableProceeds"), dep("../writableCostBasis")),
               switch((op("IsComplete", dep("../writableAdjustment")), dep("../writableAdjustment")),
                      ("else", dollar(0)))),
            "Proceeds less basis, plus the adjustment."),
    derived(f"{SALES}/*/isShortTerm", "Short-term sale",
            cmp("Equal", dep("../term"), '<Enum optionsPath="/capitalSaleTermOptions">shortTerm</Enum>')),
    derived(f"{SALES}/*/shortTermGainOrLoss", "Short-term gain or loss",
            switch((dep("../isShortTerm"), dep("../gainOrLoss")), ("else", dollar(0)))),
    derived(f"{SALES}/*/longTermGainOrLoss", "Long-term gain or loss",
            switch((dep("../isShortTerm"), dollar(0)), ("else", dep("../gainOrLoss")))),
    derived("/hasCapitalSales", "The return has at least one sale of a capital asset",
            switch((op("IsComplete", dep(SALES)), cmp("GreaterThan", op("CollectionSize", dep(SALES)), "<Int>0</Int>")),
                   ("else", "<False />"))),
    writable("/shortTermCapitalLossCarryover", "Short-term capital loss carryover from last year (Schedule D line 6)",
             description="Entered as a positive amount, from last year's Capital Loss Carryover Worksheet."),
    writable("/longTermCapitalLossCarryover", "Long-term capital loss carryover from last year (Schedule D line 14)",
             description="Entered as a positive amount, from last year's Capital Loss Carryover Worksheet."),

    # ---------------------------------------------------------------- Schedule D
    derived("/netShortTermCapitalGainOrLoss", "Net short-term capital gain or loss (Schedule D line 7)",
            op("Round", sub(total(SALES, "shortTermGainOrLoss"), or_zero("/shortTermCapitalLossCarryover")))),
    derived("/netLongTermCapitalGainOrLoss", "Net long-term capital gain or loss (Schedule D line 15)",
            op("Round", sub(op("Add", total(SALES, "longTermGainOrLoss"), dep("/capitalGainDistributions")),
                            or_zero("/longTermCapitalLossCarryover")))),
    derived("/scheduleDNetGainOrLoss", "Combined net gain or loss (Schedule D line 16)",
            op("Add", dep("/netShortTermCapitalGainOrLoss"), dep("/netLongTermCapitalGainOrLoss"))),
    derived("/capitalLossLimit", "Most capital loss deductible this year (Schedule D line 21)",
            switch((dep("/isFilingStatusMFS"), dollar(1500)), ("else", dollar(3000))), "IRC 1211(b)."),
    derived("/netCapitalGainOrDeductibleLoss", "Capital gain or loss (Form 1040 line 7)",
            switch((cmp("GreaterThanOrEqual", dep("/scheduleDNetGainOrLoss"), dollar(0)), dep("/scheduleDNetGainOrLoss")),
                   ("else", sub(dollar(0), op("LesserOf", dep("/capitalLossLimit"),
                                              sub(dollar(0), dep("/scheduleDNetGainOrLoss")))))),
            "A net gain in full; a net loss up to the limit. The rest of a loss carries to next year, "
            "which the software does not work out."),
    derived("/capitalLossExceedsLimit", "Part of the capital loss carries over to next year (worksheet not built)",
            cmp("LessThan", dep("/scheduleDNetGainOrLoss"), sub(dollar(0), dep("/capitalLossLimit")))),
    derived("/scheduleDRequired", "Schedule D is required",
            op("Any", dep("/hasCapitalSales"),
               cmp("GreaterThan", or_zero("/shortTermCapitalLossCarryover"), dollar(0)),
               cmp("GreaterThan", or_zero("/longTermCapitalLossCarryover"), dollar(0))),
            "With capital gain distributions alone, Form 1040 line 7 is used with the box checked."),
    derived("/netCapitalGainForTax", "Net capital gain taxed at the capital gain rates (worksheet line 3)",
            switch((op("All", cmp("GreaterThan", dep("/netLongTermCapitalGainOrLoss"), dollar(0)),
                       cmp("GreaterThan", dep("/scheduleDNetGainOrLoss"), dollar(0))),
                    op("LesserOf", dep("/netLongTermCapitalGainOrLoss"), dep("/scheduleDNetGainOrLoss"))),
                   ("else", dollar(0))),
            "The smaller of Schedule D line 15 or 16, when both are gains."),

    # ---------------------------------------------------------------- QDCG tax worksheet
    derived("/qdcgPreferentialIncome", "Qualified dividends plus net capital gain (worksheet line 4)",
            op("Add", dep("/totalQualifiedDividends"), dep("/netCapitalGainForTax"))),
    derived("/usesQdcgWorksheet", "Tax is figured with the Qualified Dividends and Capital Gain Tax Worksheet",
            cmp("GreaterThan", dep("/qdcgPreferentialIncome"), dollar(0))),
    derived("/qdcgOrdinaryIncome", "Taxable income taxed at ordinary rates (worksheet line 5)",
            op("GreaterOf", dollar(0), sub(dep("/taxableIncome"), dep("/qdcgPreferentialIncome")))),
    derived("/maximumZeroRateAmount", "Maximum zero rate amount (worksheet line 6)",
            by_status(98900, 49450, 66200, 49450), "Rev. Proc. 2025-32 section 4.03."),
    derived("/maximum15PercentRateAmount", "Maximum 15 percent rate amount (worksheet line 13)",
            by_status(613700, 306850, 579600, 545500), "Rev. Proc. 2025-32 section 4.03."),
    derived("/qdcgLine7", "Worksheet line 7", op("LesserOf", dep("/taxableIncome"), dep("/maximumZeroRateAmount"))),
    derived("/qdcgAmountAtZeroRate", "Amount taxed at 0 percent (worksheet line 9)",
            sub(dep("/qdcgLine7"), op("LesserOf", dep("/qdcgOrdinaryIncome"), dep("/qdcgLine7")))),
    derived("/qdcgLine10", "Worksheet line 10", op("LesserOf", dep("/taxableIncome"), dep("/qdcgPreferentialIncome"))),
    derived("/qdcgAmountAt15PercentRate", "Amount taxed at 15 percent (worksheet line 17)",
            op("LesserOf", sub(dep("/qdcgLine10"), dep("/qdcgAmountAtZeroRate")),
               op("GreaterOf", dollar(0),
                  sub(op("LesserOf", dep("/taxableIncome"), dep("/maximum15PercentRateAmount")),
                      op("Add", dep("/qdcgOrdinaryIncome"), dep("/qdcgAmountAtZeroRate")))))),
    derived("/qdcgAmountAt20PercentRate", "Amount taxed at 20 percent (worksheet line 20)",
            sub(dep("/qdcgLine10"), dep("/qdcgAmountAtZeroRate"), dep("/qdcgAmountAt15PercentRate"))),
    derived("/qdcgWorksheetTax", "Tax from the worksheet before comparing with the regular tax (line 23)",
            op("Round", op("Add", rate("15/100", dep("/qdcgAmountAt15PercentRate")),
                           rate("20/100", dep("/qdcgAmountAt20PercentRate")), dep("/taxOnQdcgOrdinaryIncome"))),
            "/taxOnQdcgOrdinaryIncome is the ordinary tax computation applied to worksheet line 5; "
            "tools/make_ty2026.py copies it from the regular computation so the two cannot drift."),

    # ---------------------------------------------------------------- withholding and flags
    derived("/investmentFederalIncomeTaxWithheld", "Federal income tax withheld on Forms 1099-DIV and 1099-B",
            op("Add", total(DIV, "federalWithholding"), total(SALES, "federalWithholding"))),
    derived("/investmentIncomeForNiit", "Interest, dividends and capital gains, for the Form 8960 check",
            op("Add", dep("/interestIncome"), dep("/totalOrdinaryDividends"),
               op("GreaterOf", dollar(0), dep("/netCapitalGainOrDeductibleLoss")))),
    derived("/niitMayApply", "The net investment income tax may apply (Form 8960, not supported)",
            op("All", cmp("GreaterThan", dep("/investmentIncomeForNiit"), dollar(0)),
               cmp("GreaterThan", dep("/agi"), by_status(250000, 125000, 200000, 200000))), "IRC 1411."),
    derived("/has28PercentOr1250Gain", "Gain taxed under the Schedule D Tax Worksheet was entered (not supported)",
            cmp("GreaterThan", op("Add", total(DIV, "unrecaptured1250Gain"), total(DIV, "section1202Gain"),
                                  total(DIV, "collectiblesGain")), dollar(0))),
    derived("/investmentsOutOfScope", "This return's investment facts are outside what the software supports",
            op("Any", dep("/has28PercentOr1250Gain"), dep("/niitMayApply"))),
    derived("/foreignTaxPaidNotClaimed", "Foreign tax was entered; the foreign tax credit is not computed",
            cmp("GreaterThan", dep("/foreignTaxPaid"), dollar(0))),
]

OUT.write_text(module(HEADER, f))
print("wrote", OUT)

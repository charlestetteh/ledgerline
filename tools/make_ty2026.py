"""Build the tax year 2026 fact dictionary from the vendored Direct File TY2024 one.

Usage: python tools/make_ty2026.py

The vendored dictionary stays untouched. Every change is listed here with its source, and the
tool fails if a constant it expects to replace is not found, so nothing changes silently.
Output: rules/ty2026/*.xml (committed, so the diff against the vendor copy can be reviewed).

Sources
  RP   Rev. Proc. 2025-32 (2026 inflation adjustments, incl. OBBBA amendments)
  HSA  Rev. Proc. 2025-19 (2026 HSA / HDHP amounts)
  N67  Notice 2025-67 (2026 saver's credit AGI limits)
  SSA  SSA 2026 contribution and benefit base ($184,500)
  CAL  calendar facts for the 2026 filing year
"""
import re
import shutil
from decimal import ROUND_HALF_UP
from decimal import Decimal as D
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "vendor" / "direct-file-ty2024" / "tax"
ADD = ROOT / "rules" / "additions-ty2026"
OUT = ROOT / "rules" / "ty2026"

RATES = [D("0.10"), D("0.12"), D("0.22"), D("0.24"), D("0.32"), D("0.35"), D("0.37")]
# Upper bounds of the 10% .. 35% brackets. Order follows the fact: MFJ/QSS, HOH, single, MFS.
BRACKETS_2024 = [
    [23200, 94300, 201050, 383900, 487450, 731200],
    [16550, 63100, 100500, 191950, 243700, 609350],
    [11600, 47150, 100525, 191950, 243725, 609350],
    [11600, 47150, 100525, 191950, 243725, 365600],
]
BRACKETS_2026 = [  # RP section 4.01, tables 1 (MFJ), 2 (HOH), 3 (unmarried), 4 (MFS)
    [24800, 100800, 211400, 403550, 512450, 768700],
    [17700, 67450, 105700, 201750, 256200, 640600],
    [12400, 50400, 105700, 201775, 256225, 640600],
    [12400, 50400, 105700, 201775, 256225, 384350],
]
# Base tax printed in RP for the top bracket of each table; checked against our arithmetic.
TOP_BASE_2026 = ["206583.50", "191171", "192979.25", "103291.75"]


def fmt(x: D) -> str:
    return str(int(x)) if x == x.to_integral() else f"{x:.2f}"


def bracket_literals(t):
    """The Dollar literals of one filing status, in the order the fact lists them."""
    base, bases, prev = D(0), [], 0
    for rate, top in zip(RATES, t):
        base += rate * (top - prev)
        bases.append(base)
        prev = top
    seq = [t[0]]
    for i in range(1, 6):
        seq += [t[i], bases[i - 1], t[i - 1]]
    seq += [t[5], bases[5], t[5]]
    return [fmt(D(v)) for v in seq]


def bracket_pairs():
    pairs = []
    for old, new, top in zip(BRACKETS_2024, BRACKETS_2026, TOP_BASE_2026):
        n = bracket_literals(new)
        assert n[-2] == fmt(D(top)), (n[-2], top)
        pairs += list(zip(bracket_literals(old), n))
    return pairs


# (module, fact path, [(old literal, new literal), ...] in document order, source)
CONSTANTS = [
    ("constants", "/taxYear", [("2024", "2026")], "CAL"),
    ("constants", "/defaultTaxDay", [("2025-04-15", "2027-04-15")], "CAL"),
    ("constants", "/resubmissionDeadline", [("2025-04-20", "2027-04-20")], "CAL"),
    ("constants", "/massachusettsAndMaineDeadline", [("2025-04-15", "2027-04-15")], "CAL"),
    ("constants", "/hsaForm5498DueDate", [("2025-06-02", "2027-06-01")], "CAL: May 31, 2027 is Memorial Day"),
    ("ptc", "/federalPovertyLineMagicNumberStartingNumber", [("18210", "19550"), ("16770", "17990"), ("14580", "15650")],
     "FPL: 2025 HHS poverty guidelines (90 FR 5917), which Form 8962 for 2026 uses"),
    ("ptc", "/federalPovertyLineMagicNumberIncrement", [("6430", "6880"), ("5910", "6330"), ("5140", "5500")], "FPL"),
    ("constants", "/hsaSelfOnlyCoverageLimit", [("4150", "4400")], "HSA"),
    ("constants", "/hsaFamilyCoverageLimit", [("8300", "8750")], "HSA"),
    ("constants", "/hdhpMinAnnualDeductibleSelf", [("1600", "1700")], "HSA"),
    ("constants", "/hdhpMinAnnualDeductibleFamily", [("3200", "3400")], "HSA"),
    ("constants", "/hdhpMaxOOPExpensesSelf", [("8050", "8500")], "HSA"),
    ("constants", "/hdhpMaxOOPExpensesFamily", [("16100", "17000")], "HSA"),
    ("filers", "/filers/*/dateOfBirth", [("2024-01-01", "2026-01-01")], "CAL"),
    ("filers", "/secondaryFilerDateOfDeath", [("2025-01-01", "2027-01-01")], "CAL"),
    ("imported", "/importedPrimaryFilerDateOfBirth", [("2024-01-01", "2026-01-01")], "CAL"),
    ("familyAndHousehold", "/familyAndHousehold/*/dateOfBirth", [("2025-01-01", "2027-01-01")], "CAL"),
    ("form1099Rs", "/form1099Rs/*/writableDateOfPayment", [("2025-01-01", "2027-01-01")], "CAL"),
    ("familyAndHousehold", "/grossIncomeLimit", [("5050", "5300")], "RP 4.23"),
    ("standardDeduction", "/MFJStandardDeduction", [("29200", "32200")], "RP 4.14"),
    ("standardDeduction", "/singleOrMFSStandardDeduction", [("14600", "16100")], "RP 4.14"),
    ("standardDeduction", "/HoHStandardDeduction", [("21900", "24150")], "RP 4.14"),
    ("standardDeduction", "/additionalStandardDeductionMultiplier", [("1950", "2050"), ("1550", "1650")], "RP 4.14(3)"),
    ("standardDeduction", "/minimumStandardDeduction", [("1300", "1350"), ("450", "450")], "RP 4.14(2)"),
    ("taxCalculations", "/tentativeTaxFromTaxableIncome", bracket_pairs(), "RP 4.01"),
    ("ctcOdc", "/maxCtcAmount", [("2000", "2200")], "RP 4.05"),
    ("ctcOdc", "/maxActcAmount", [("1700", "1700")], "RP 4.05"),
    ("educatorAdjustment", "/maxIndividualEducatorExpensesLimit", [("300", "350")], "RP 4.12"),
    ("educatorAdjustment", "/primaryEducatorExpensesWritable", [("300", "350")], "RP 4.12"),
    ("educatorAdjustment", "/secondaryEducatorExpensesWritable", [("300", "350")], "RP 4.12"),
    ("eitc", "/phaseInEndsFor0QualifyingChildren", [("8260", "8680")], "RP 4.06"),
    ("eitc", "/phaseInEndsFor1QualifyingChild", [("12390", "13020")], "RP 4.06"),
    ("eitc", "/phaseInEndsFor2OrMoreQualifyingChildren", [("17400", "18290")], "RP 4.06"),
    ("eitc", "/eitcPhaseOutThreshold",
     [("10330", "10860"), ("22720", "23890"), ("17250", "18140"), ("29640", "31160")], "RP 4.06"),
    ("eitc", "/belowEitcInvestmentIncomeLimit", [("11600", "12200")], "RP 4.06(2)"),
    ("eitc", "/eitcMfjLimitWithThreeOrMoreChildren", [("66819", "70244")], "RP 4.06"),
    ("eitc", "/eitcSelfLimitWithThreeOrMoreChildren", [("59899", "62974")], "RP 4.06"),
    ("eitc", "/eitcMfjLimitWithTwoChildren", [("62688", "65899")], "RP 4.06"),
    ("eitc", "/eitcSelfLimitWithTwoChildren", [("55768", "58629")], "RP 4.06"),
    ("eitc", "/eitcMfjLimitWithOneChild", [("56004", "58863")], "RP 4.06"),
    ("eitc", "/eitcSelfLimitWithOneChild", [("49084", "51593")], "RP 4.06"),
    ("eitc", "/eitcMfjLimitWithZeroChildren", [("25511", "26820")], "RP 4.06"),
    ("eitc", "/eitcSelfLimitWithZeroChildren", [("18591", "19540")], "RP 4.06"),
    ("formW2s", "/maxOasdiWagesOnMultipleW2sForOnePerson", [("168600", "184500")], "SSA"),
    ("saversCredits", "/maxIncomeLimitForMFJ", [("76500", "80500")], "N67"),
    ("saversCredits", "/maxIncomeLimitForHOH", [("57375", "60375")], "N67"),
    ("saversCredits", "/maxIncomeLimitForOther", [("38250", "40250")], "N67"),
    ("saversCredits", "/saversCreditAgiLimitForFiftyPercent",
     [("46000", "48500"), ("34500", "36375"), ("23000", "24250")], "N67"),
    ("saversCredits", "/saversCreditAgiLimitForTwentyPercent",
     [("50000", "52500"), ("37500", "39375"), ("25000", "26250")], "N67"),
    ("cdcc", "/cdccMaximumExclusionForMFS", [("2500", "3750")], "IRC 129(a)(2)(A) for years after 2025"),
    ("cdcc", "/cdccMaximumExclusionForNonMFS", [("5000", "7500")], "IRC 129(a)(2)(A) for years after 2025"),
    ("cdcc", "/cdccMaxAllowedCreditWithOneQP", [("1050", "1500")], "50% of $3,000, IRC 21"),
    ("cdcc", "/cdccMaxAllowedCreditWithTwoQP", [("2100", "3000")], "50% of $6,000, IRC 21"),
    ("cdcc", "/cdccMaxAllowedPercentageTY2024", [("35", "50")], "IRC 21(a)(2); fact keeps its Direct File name"),
    ("studentLoanAdjustment", "/maxIncomeForNonMFJStudentLoanInterestDeduction", [("95000", "100000")], "RP 4.29"),
    ("studentLoanAdjustment", "/maxIncomeForMFJStudentLoanInterestDeduction", [("195000", "205000")], "RP 4.29"),
    ("studentLoanAdjustment", "/studentLoanPhaseOutStart", [("80000", "85000")], "RP 4.29"),
    ("studentLoanAdjustment", "/studentLoanPhaseOutStartMfj", [("165000", "175000")], "RP 4.29"),
    ("studentLoanAdjustment", "/studentLoanPhaseOutComplete", [("95000", "100000")], "RP 4.29"),
    ("studentLoanAdjustment", "/studentLoanPhaseOutCompleteMfj", [("195000", "205000")], "RP 4.29"),
]

# (module, fact path, dependency already in the fact, dependency to add right after it, why)
ADDED_TERMS = [
    ("taxCalculations", "/totalDeductions", "/standardOrItemizedDeductions", "/qualifiedBusinessIncomeDeduction",
     "Form 1040: qualified business income deduction (IRC 199A)"),
    ("taxCalculations", "/totalDeductions", "/qualifiedBusinessIncomeDeduction", "/schedule1ATotalDeductions",
     "Schedule 1-A deductions reduce taxable income (IRC 63(b)(5)-(7), 151(d)(5)(C))"),
    ("taxCalculations", "/totalDeductions", "/schedule1ATotalDeductions", "/charitableDeductionForNonItemizers",
     "Cash gifts by non-itemizers reduce taxable income (IRC 63(b)(4), 170(p))"),
    ("familyAndHousehold", "/familyAndHousehold/*/eligibleCtc", "../ssnValidForEmployment", "/ctcTaxpayerHasSsn",
     "No child tax credit unless a filer has a qualifying SSN (IRC 24(h)(7)); the child then counts for the "
     "credit for other dependents, which the existing rule for that credit already does"),
    ("income", "/otherIncome", "/schedule1TotalOtherIncome", "/businessIncome",
     "Schedule 1 line 3 flows to Form 1040 line 8 with the other additional income"),
    ("taxCalculations", "/adjustmentsToIncomeExcludingStudentLoanInterest", "/educatorExpensesAdjustment",
     "/deductibleSelfEmploymentTax", "Schedule 1 line 15, IRC 164(f)"),
    ("taxCalculations", "/totalTax", "/taxLessNonRefundableCredits", "/line21OfSchedule2",
     "Other taxes from Schedule 2 are added after nonrefundable credits (Form 1040 line 23)"),
    ("taxCalculations", "/form1099Withholding", "/form1099RsFederalIncomeTaxWithheld",
     "/form1099NecAndKFederalIncomeTaxWithheld", "Box 4 of Forms 1099-NEC and 1099-K (Form 1040 line 25b)"),
    ("taxCalculations", "/form1099Withholding", "/form1099NecAndKFederalIncomeTaxWithheld",
     "/investmentFederalIncomeTaxWithheld", "Box 4 of Forms 1099-DIV and 1099-B (Form 1040 line 25b)"),
]

# (module, fact path, old dependency, new dependency, why): Direct File used wages as earned income
# everywhere because it had no self-employment. These facts mean earned income, so they switch.
_EARNED = "earned income includes net self-employment earnings (IRC 32(c)(2), 24(d), 21(d), 63(c)(5))"
SWAPPED = [(m, f, "/employerIncomeSubtotal", "/earnedIncomeSubtotal", _EARNED) for m, f in [
    ("standardDeduction", "/minimumStandardDeduction"),
    ("eitc", "/eitcRoundedEarnedIncomeWithoutCombatPay"),
    ("eitc", "/earnedIncomePlusPrimaryCombatPay"),
    ("eitc", "/earnedIncomePlusSpouseCombatPay"),
    ("eitc", "/earnedIncomePlusBothTPCombatPay"),
    ("eitc", "/belowEitcEarnedIncomeLimit"),
    ("income", "/earnedIncomeWithAllCombatPay"),
]] + [(m, f, f"/{w}FilerEmployerIncomeSubtotalBase", f"/{w}FilerEarnedIncomeBase", _EARNED) for m, f, w in [
    ("cdcc", "/maybeEligibleForCdccBase", "primary"),
    ("cdcc", "/maybeEligibleForCdccBase", "secondary"),
    ("income", "/cdccPrimaryEarnedIncomeWithCombatPayForCredits", "primary"),
    ("income", "/cdccSecondaryEarnedIncomeWithCombatPayForCredits", "secondary"),
    ("income", "/cdccEarnedIncomePrimaryFilerLine18", "primary"),
    ("income", "/cdccEarnedIncomeSecondaryFilerPartIII", "secondary"),
]]

QBI_DEDUCTION = """<Derived>
        <!-- Form 8995 below the threshold, with the IRC 199A(i) floor that starts in 2026: at least
             $400 when qualified business income is $1,000 or more. Material participation is
             assumed; /selfEmploymentOutOfScope flags a return where it is not so. With no
             business income the deduction is 20 percent of section 199A dividends, within the
             taxable income limit. -->
        <Switch>
          <Case>
            <When>
              <GreaterThanOrEqual>
                <Left>
                  <Dependency module="selfEmployment" path="/qualifiedBusinessIncome" />
                </Left>
                <Right>
                  <Dollar>1000</Dollar>
                </Right>
              </GreaterThanOrEqual>
            </When>
            <Then>
              <GreaterOf>
                <Dollar>400</Dollar>
                <Dependency module="selfEmployment" path="/qualifiedBusinessIncomeDeductionBeforeMinimum" />
              </GreaterOf>
            </Then>
          </Case>
          <Case>
            <When>
              <True />
            </When>
            <Then>
              <Dependency module="selfEmployment" path="/qualifiedBusinessIncomeDeductionBeforeMinimum" />
            </Then>
          </Case>
        </Switch>
      </Derived>"""


def _steps(threshold: int, per: int) -> str:
    """Whole-dollar AGI over a threshold, counted in steps of `per`, a part step counting as one."""
    return f"""<LesserOf>
                    <Dollar>15</Dollar>
                    <StepwiseMultiply>
                      <Multiplicand>
                        <Add>
                          <GreaterOf>
                            <Dollar>0</Dollar>
                            <Subtract>
                              <Minuend>
                                <Dependency module="taxCalculations" path="/agi" />
                              </Minuend>
                              <Subtrahends>
                                <Dollar>{threshold}</Dollar>
                              </Subtrahends>
                            </Subtract>
                          </GreaterOf>
                          <Dollar>{per - 1}.99</Dollar>
                        </Add>
                      </Multiplicand>
                      <Rate>
                        <Rational>1/{per}</Rational>
                      </Rate>
                    </StepwiseMultiply>
                  </LesserOf>"""


def _cdcc_rate(threshold: int, per: int) -> str:
    return f"""<Divide>
                <Dividend>
                  <Subtract>
                    <Minuend>
                      <Dollar>50</Dollar>
                    </Minuend>
                    <Subtrahends>
                      {_steps(15000, 2000)}
                      {_steps(threshold, per)}
                    </Subtrahends>
                  </Subtract>
                </Dividend>
                <Divisors>
                  <Int>100</Int>
                </Divisors>
              </Divide>"""


CDCC_RATE_2026 = f"""<Derived>
        <!-- IRC 21(a)(2) as amended by Public Law 119-21 for years after 2025: 50 percent, less one
             point per $2,000 or part of AGI over $15,000 (not below 35), less one more point per
             $2,000 ($4,000 joint) or part of AGI over $75,000 ($150,000 joint) (not below 20). -->
        <Switch>
          <Case>
            <When>
              <LessThanOrEqual>
                <Left>
                  <Dependency module="taxCalculations" path="/agi" />
                </Left>
                <Right>
                  <Dollar>0</Dollar>
                </Right>
              </LessThanOrEqual>
            </When>
            <Then>
              <Dollar>0.00</Dollar>
            </Then>
          </Case>
          <Case>
            <When>
              <Dependency module="filingStatus" path="/isFilingStatusMFJ" />
            </When>
            <Then>
              {_cdcc_rate(150000, 4000)}
            </Then>
          </Case>
          <Case>
            <When>
              <True />
            </When>
            <Then>
              {_cdcc_rate(75000, 2000)}
            </Then>
          </Case>
        </Switch>
      </Derived>"""

# (module, fact path, new <Derived> block, why)
def _just(path: str, why: str) -> str:
    return f"""<Derived>
        <!-- {why} -->
        <Dependency path="{path}" />
      </Derived>"""


# Rev. Proc. 2025-25: (from percent of poverty line, to percent, initial percentage, final percentage)
PTC_BANDS_2026 = [(133, 150, "3.14", "4.19"), (150, 200, "4.19", "6.60"), (200, 250, "6.60", "8.44"),
                  (250, 300, "8.44", "9.96")]
PTC_FLOOR_2026, PTC_TOP_2026 = "2.10", "9.96"


def applicable_figure_2026(percent: int) -> int:
    """Form 8962 Table 2 for 2026, in ten-thousandths: straight-line between a band's initial and
    final percentages, rounded half up to four decimal places. Checked against the IRS draft
    instructions of 2026-10-20 in tests/test_ptc2026.py."""
    if percent < 133:
        return int(D(PTC_FLOOR_2026) * 100)
    for low, high, first, last in PTC_BANDS_2026:
        if low <= percent < high:
            exact = D(first) + (D(last) - D(first)) * (percent - low) / (high - low)
            return int((exact * 100).quantize(D(1), rounding=ROUND_HALF_UP))
    return int(D(PTC_TOP_2026) * 100)


def _figure_cases() -> str:
    def case(test: str, n: int, value: int) -> str:
        return f"""          <Case>
            <When>
              <{test}>
                <Left>
                  <Dependency path="/householdIncomeAsPercent" />
                </Left>
                <Right>
                  <Int>{n}</Int>
                </Right>
              </{test}>
            </When>
            <Then>
              <Rational>{value}/10000</Rational>
            </Then>
          </Case>"""
    cases = [case("LessThan", 133, applicable_figure_2026(0))]
    cases += [case("Equal", n, applicable_figure_2026(n)) for n in range(133, 300)]
    cases.append(case("GreaterThanOrEqual", 300, applicable_figure_2026(300)))
    return "\n".join(cases)


PTC_APPLICABLE_FIGURE_2026 = f"""<Derived>
        <!-- Form 8962 Table 2 for 2026 (Rev. Proc. 2025-25), one case per whole percent. Written by
             tools/make_ty2026.py. Above 400 percent there is no credit at all; see
             /notPtcApplicableTaxPayer. -->
        <Switch>
{_figure_cases()}
        </Switch>
      </Derived>"""

PTC_NO_REPAYMENT_LIMIT = """<Derived>
        <!-- IRC 36B(f)(2)(B) was repealed for years after 2025 (Public Law 119-21 section 71305).
             Zero here means "no limitation": the whole excess advance payment is repaid.
             Lines 28 and 29 of the 2026 Form 8962 are reserved. -->
        <Dollar>0</Dollar>
      </Derived>"""

PTC_NO_ALIEN_EXCEPTION = """<Derived>
        <!-- IRC 36B(c)(1)(B) was repealed for years after 2025 (Public Law 119-21 section 71302):
             income under 100 percent of the poverty line no longer qualifies on the ground that
             immigration status bars Medicaid. Kept as a Switch so it stays unanswered, as
             before, for returns it never applied to. -->
        <Switch>
          <Case>
            <When>
              <Dependency path="/maybeApplicableTpAndNoAptcAndBelow100PovertyThreshold" />
            </When>
            <Then>
              <False />
            </Then>
          </Case>
        </Switch>
      </Derived>"""

PTC_NOT_APPLICABLE_2026 = """<Derived>
        <!-- 2026: the 400 percent limit is back (the 2021-2025 suspension in IRC 36B(c)(1)(E) ended).
             Form 8962 line 6: 401 on line 5 means no credit, and every advance payment is repaid. -->
        <Any>
          <All>
            <IsComplete>
              <Dependency path="/notPtcApplicableTaxPayerSoFar" />
            </IsComplete>
            <Dependency path="/notPtcApplicableTaxPayerSoFar" />
          </All>
          <Not>
            <Dependency path="/below100ThresholdAndNotEligibleForMedicaidBecauseOfImmigrationStatus" />
          </Not>
          <Dependency path="/filerNotQualifiedForPtcBecauseOfStatusAndResidenceInfo" />
          <All>
            <IsComplete>
              <Dependency path="/isHouseholdIncome401PercentOfPovertyLine" />
            </IsComplete>
            <Dependency path="/isHouseholdIncome401PercentOfPovertyLine" />
          </All>
        </Any>
      </Derived>"""

TAX_EXEMPT_INTEREST = """<Derived>
        <Round>
          <Add>
            <CollectionSum>
              <Dependency path="/interestReports/*/taxExemptInterest" />
            </CollectionSum>
            <Dependency path="/exemptInterestDividends" />
          </Add>
        </Round>
      </Derived>"""

QDCG_TAX = """<Derived>
        <!-- Form 1040 line 16. With qualified dividends or a net capital gain the tax is the smaller
             of the worksheet tax and the regular tax (worksheet lines 23 to 25). -->
        <Switch>
          <Case>
            <When>
              <Dependency path="/usesQdcgWorksheet" />
            </When>
            <Then>
              <LesserOf>
                <Dependency path="/qdcgWorksheetTax" />
                <Dependency path="/regularTaxOnTaxableIncome" />
              </LesserOf>
            </Then>
          </Case>
          <Case>
            <When>
              <True />
            </When>
            <Then>
              <Dependency path="/regularTaxOnTaxableIncome" />
            </Then>
          </Case>
        </Switch>
      </Derived>"""

# (module, fact to copy, new path, {dependency: replacement}): the same computation applied to
# another amount. Copies are taken after the constants are patched, so they carry 2026 figures.
COPIED = [
    ("taxCalculations", "/tentativeTaxFromTaxableIncome", "/regularTaxOnTaxableIncome", {}),
    ("taxCalculations", "/roundedTaxableIncome", "/roundedQdcgOrdinaryIncome",
     {"/taxableIncome": "/qdcgOrdinaryIncome"}),
    ("taxCalculations", "/tentativeTaxFromTaxableIncome", "/taxOnQdcgOrdinaryIncome",
     {"/roundedTaxableIncome": "/roundedQdcgOrdinaryIncome", "/taxableIncome": "/qdcgOrdinaryIncome"}),
]

NEW_DERIVED = [
    ("schedule3", "/sched3Line3", _just("/nonrefundableEducationCredits", "Form 8863 line 19"), "Form 8863"),
    ("taxCalculations", "/americanOpportunityCredit",
     _just("/refundableAmericanOpportunityCredit", "Form 8863 line 8"), "Form 8863"),
    ("taxCalculations", "/qualifiedBusinessIncomeDeduction", QBI_DEDUCTION, "IRC 199A, Form 8995"),
    ("cdcc", "/cdccCareExpensesDecimalAmount", CDCC_RATE_2026, "IRC 21(a)(2) for 2026"),
    ("ptc", "/applicableFigure", PTC_APPLICABLE_FIGURE_2026, "Rev. Proc. 2025-25; Form 8962 Table 2"),
    ("ptc", "/ptcRepaymentLimitation", PTC_NO_REPAYMENT_LIMIT, "Public Law 119-21 section 71305"),
    ("ptc", "/below100ThresholdAndNotEligibleForMedicaidBecauseOfImmigrationStatus", PTC_NO_ALIEN_EXCEPTION,
     "Public Law 119-21 section 71302"),
    ("ptc", "/notPtcApplicableTaxPayer", PTC_NOT_APPLICABLE_2026, "400 percent limit returns in 2026"),
    ("income", "/qualifiedDividends", _just("/totalQualifiedDividends", "Forms 1099-DIV box 1b"), "Form 1099-DIV"),
    ("income", "/ordinaryDividends", _just("/totalOrdinaryDividends", "Forms 1099-DIV box 1a"), "Form 1099-DIV"),
    ("income", "/capitalGainsOrLosses", _just("/netCapitalGainOrDeductibleLoss", "Schedule D line 16 or 21"),
     "Schedule D; IRC 1211(b)"),
    ("interest", "/taxExemptInterest", TAX_EXEMPT_INTEREST, "Form 1040 line 2a includes exempt-interest dividends"),
    ("taxCalculations", "/tentativeTaxFromTaxableIncome", QDCG_TAX,
     "Qualified Dividends and Capital Gain Tax Worksheet (IRC 1(h))"),
    ("taxCalculations", "/line21OfSchedule2", _just("/selfEmploymentTax", "Schedule 2 line 4"),
     "Schedule 2 line 21: self-employment tax is the only other tax the software computes"),
]

# Parts of the TY2024 dictionary that are known to be wrong for 2026 and are NOT yet updated.
NOT_YET_2026 = {
    "ptc": "Premium tax credit: updated for the table, poverty lines, 400 percent limit, repayment and the "
           "under-100-percent rule, but not yet proven on enough worked returns; see docs/ty2026.md.",
    "constants:/alaskaPfdAmountDividendPortion": "Alaska PFD amounts are the 2024 figures.",
    "hsa": "2026 eligibility changes (bronze and catastrophic plans, direct primary care) are not built.",
    "mef": "Form line numbers and XML mappings are still the 2024 ones.",
}

LITERAL = re.compile(r"<(Dollar|Int|Day)>(\s*)([^<\s]+)(\s*)</\1>")


def fact_span(text: str, path: str):
    m = re.search(r'<Fact path="%s">.*?</Fact>' % re.escape(path), text, re.S)
    if not m:
        raise SystemExit(f"fact not found: {path}")
    return m.start(), m.end()


def patch_constants(text: str, path: str, pairs) -> str:
    start, end = fact_span(text, path)
    body, pos, out = text[start:end], 0, []
    for old, new in pairs:
        for m in LITERAL.finditer(body, pos):
            if m.group(3) == old:
                out.append(body[pos:m.start(3)] + new)
                pos = m.end(3)
                break
        else:
            raise SystemExit(f"{path}: literal {old} not found in order")
    body = "".join(out) + body[pos:]
    body = body.replace("<TaxYear>2024</TaxYear>", "<TaxYear>2026</TaxYear>")
    return text[:start] + body + text[end:]


def _dependency(path: str) -> re.Pattern:
    return re.compile(r'([ \t]*)<Dependency (?:module="\w+" )?path="%s"\s*/>' % re.escape(path))


def add_term(text: str, path: str, anchor: str, new: str) -> str:
    start, end = fact_span(text, path)
    body = text[start:end]
    found = _dependency(anchor).findall(body)
    if len(found) != 1:
        raise SystemExit(f"{path}: expected one use of {anchor}, found {len(found)}")
    body = _dependency(anchor).sub(lambda m: f'{m.group(0)}\n{m.group(1)}<Dependency path="{new}" />', body)
    return text[:start] + body + text[end:]


def swap_dependency(text: str, path: str, old: str, new: str) -> str:
    start, end = fact_span(text, path)
    body, n = _dependency(old).subn(lambda m: f'{m.group(1)}<Dependency path="{new}" />', text[start:end])
    if n == 0:
        raise SystemExit(f"{path}: no use of {old}")
    return text[:start] + body + text[end:]


def patch_derived(text: str, path: str, derived: str) -> str:
    start, end = fact_span(text, path)
    body = text[start:end]
    s, e = body.index("<Derived>"), body.index("</Derived>") + len("</Derived>")
    return text[:start] + body[:s] + derived + body[e:] + text[end:]


def copy_fact(text: str, path: str, new_path: str, renames: dict[str, str]) -> str:
    start, end = fact_span(text, path)
    body = text[start:end].replace(f'<Fact path="{path}">', f'<Fact path="{new_path}">', 1)
    body = re.sub(r"[ \t]*<Export[^>]*/>\n|[ \t]*<ExportZero />\n", "", body)
    for old, new in renames.items():
        body = _dependency(old).sub(lambda m: f'{m.group(1)}<Dependency path="{new}" />', body)
    marker = "\n  </Facts>"
    at = text.rindex(marker)
    return text[:at] + "\n    " + body + "\n" + text[at:]


def build() -> dict[str, str]:
    texts = {f.stem: f.read_text() for f in sorted(SRC.glob("*.xml"))}
    for module, path, pairs, _source in CONSTANTS:
        texts[module] = patch_constants(texts[module], path, pairs)
    for module, path, anchor, new, _why in ADDED_TERMS:
        texts[module] = add_term(texts[module], path, anchor, new)
    for module, path, old, new, _why in SWAPPED:
        texts[module] = swap_dependency(texts[module], path, old, new)
    for module, path, new_path, renames in COPIED:
        texts[module] = copy_fact(texts[module], path, new_path, renames)
    for module, path, derived, _why in NEW_DERIVED:
        texts[module] = patch_derived(texts[module], path, derived)
    for f in sorted(ADD.glob("*.xml")):
        if f.stem in texts:
            raise SystemExit(f"addition {f.name} would overwrite a Direct File module")
        texts[f.stem] = f.read_text()
    return texts


def main() -> None:
    texts = build()
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    for name, text in texts.items():
        (OUT / f"{name}.xml").write_text(text)
    changed = sum(o != n for _, _, pairs, _ in CONSTANTS for o, n in pairs)
    print(f"wrote {OUT.relative_to(ROOT)}: {changed} constants changed, {len(ADDED_TERMS) + len(SWAPPED) + len(NEW_DERIVED) + len(COPIED)} rules rewritten, "
          f"{len(list(ADD.glob('*.xml')))} modules added")


if __name__ == "__main__":
    main()

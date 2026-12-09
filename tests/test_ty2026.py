"""Tax year 2026 rules: the generated dictionary, the yearly amounts, and Schedule 1-A.

Expected figures are worked by hand here from Rev. Proc. 2025-32 and the statute, not read
back from the rules. The saved Direct File returns are reused as inputs only; under 2026
rules everyone in them is simply two years older.
"""
import datetime
import importlib.util
from decimal import ROUND_HALF_UP
from decimal import Decimal as D
from pathlib import Path

import pytest

from ledgerline.factgraph import FactDictionary
from ledgerline.scenario import load_scenario

ROOT = Path(__file__).resolve().parent.parent
SCENARIOS = sorted((ROOT / "vendor" / "direct-file-ty2024" / "scenarios").glob("*.json"))
RULES = ROOT / "rules" / "ty2026"
DICTIONARY = FactDictionary.load(RULES)

# Rev. Proc. 2025-32 section 4.01: (top of bracket, percent)
BRACKETS = {
    "single": [(12400, 10), (50400, 12), (105700, 22), (201775, 24), (256225, 32), (640600, 35)],
    "mfj": [(24800, 10), (100800, 12), (211400, 22), (403550, 24), (512450, 32), (768700, 35)],
    "hoh": [(17700, 10), (67450, 12), (105700, 22), (201750, 24), (256200, 32), (640600, 35)],
    "mfs": [(12400, 10), (50400, 12), (105700, 22), (201775, 24), (256225, 32), (384350, 35)],
}
STATUS = {"single": "single", "marriedFilingJointly": "mfj", "qualifiedSurvivingSpouse": "mfj",
          "headOfHousehold": "hoh", "marriedFilingSeparately": "mfs"}
STANDARD = {"single": 16100, "mfj": 32200, "hoh": 24150, "mfs": 16100}


def table_income(ti: D) -> D:
    if ti < 5:
        return D(0)
    if ti < 15:
        return D(10)
    if ti < 25:
        return D(20)
    if ti < 3000:
        return (ti // 25) * 25 + D("12.5")
    if ti < 100000:
        return (ti // 50) * 50 + 25
    return ti


def independent_tax(taxable: D, status: str) -> D:
    x, tax, low = table_income(taxable), D(0), D(0)
    for high, rate in BRACKETS[status] + [(10**12, 37)]:
        if x > low:
            tax += (min(x, D(high)) - low) * rate / 100
        low = D(high)
    return tax.quantize(D(1), rounding=ROUND_HALF_UP)


def load(name: str):
    g, skipped = load_scenario(DICTIONARY, ROOT / "vendor" / "direct-file-ty2024" / "scenarios" / f"{name}.json")
    assert skipped == []
    return g



def primary(g) -> str:
    for k, v in g._values.items():
        if k.endswith("/isPrimaryFiler") and v is True:
            return k.rsplit("/", 1)[0]
    raise AssertionError("no primary filer")


def secondary(g) -> str:
    for k, v in g._values.items():
        if k.endswith("/isPrimaryFiler") and v is False:
            return k.rsplit("/", 1)[0]
    raise AssertionError("no secondary filer")


def wages_key(g) -> str:
    keys = [k for k in g._values if k.endswith("/writableWages")]
    assert len(keys) == 1
    return keys[0]


def test_generated_rules_match_the_generator():
    """rules/ty2026 must be exactly what tools/make_ty2026.py produces from the vendored rules."""
    spec = importlib.util.spec_from_file_location("make_ty2026", ROOT / "tools" / "make_ty2026.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    texts = mod.build()
    assert {f.stem for f in RULES.glob("*.xml")} == set(texts)
    for name, text in texts.items():
        assert (RULES / f"{name}.xml").read_text() == text, name


def test_tax_year_and_headline_amounts():
    g = load("single-50k-no-credits")
    assert g.get("/taxYear") == 2026
    assert g.get("/defaultTaxDay") == datetime.date(2027, 4, 15)
    assert g.get("/maxCtcAmount") == D(2200)
    assert g.get("/maxIndividualEducatorExpensesLimit") == D(350)
    assert g.get("/hsaSelfOnlyCoverageLimit") == D(4400)
    assert g.get("/hsaFamilyCoverageLimit") == D(8750)
    assert g.get("/maxOasdiWagesOnMultipleW2sForOnePerson") == D(184500)


@pytest.mark.parametrize("file", SCENARIOS, ids=lambda f: f.stem)
def test_scenario_under_2026_rules(file):
    g, skipped = load_scenario(DICTIONARY, file)
    assert skipped == []
    if file.stem == "8862-ctc-no-letter-for-improper-claims":
        # Income sits between the 2024 and 2026 student loan cutoffs, so 2026 law asks a
        # question this 2024 return never had to answer.
        assert not g.is_complete("/agi")
        return
    for path in ["/agi", "/schedule1ATotalDeductions", "/taxableIncome", "/tentativeTaxFromTaxableIncome"]:
        assert g.is_complete(path), path
    status = STATUS[g.get("/filingStatus")]
    assert g.get("/tentativeTaxFromTaxableIncome") == independent_tax(g.get("/taxableIncome"), status)
    if not g.get("/treatFilersAsDependents"):
        each = 2050 if status in ("single", "hoh") else 1650
        standard = STANDARD[status] + each * g.get("/additionalStandardDeductionItems")
        assert g.get("/standardDeduction") == standard
        expected = max(D(0), g.get("/agi") - standard - g.get("/schedule1ATotalDeductions"))
        assert g.get("/taxableIncome") == expected
    # Nothing was entered for tips, overtime or car loans, so only the senior deduction can appear.
    assert g.get("/schedule1ATotalDeductions") == g.get("/seniorDeduction").quantize(D(1), rounding=ROUND_HALF_UP)
    assert g.get("/seniorDeduction") <= (12000 if status == "mfj" else 6000)
    if status == "mfs":
        assert g.get("/seniorDeduction") == 0


def test_most_saved_returns_still_finish_under_2026_rules():
    """Ageing everyone two years makes some dependents need answers the 2024 return never gave
    (a child who is now 19, for example), so a few returns cannot reach total tax. Most must."""
    done = sum(load_scenario(DICTIONARY, f)[0].is_complete("/totalTax") for f in SCENARIOS)
    assert done >= 148, done


def test_single_50k_hand_computed_2026():
    g = load("single-50k-no-credits")
    assert g.get("/agi") == D("49667.00")            # 50,000 wages less 333 student loan interest
    assert g.get("/standardDeduction") == D("16100.00")
    assert g.get("/taxableIncome") == D("33567.00")
    assert g.get("/totalTax") == D("3781.00")        # row 33,550-33,600: 1,240 + 12% x (33,575 - 12,400)
    assert g.get("/overpayment") == D("11219.00")    # 15,000 withheld


def test_tips_and_overtime_below_the_phaseout():
    g = load("single-50k-no-credits")
    g.set("/primaryFilerQualifiedTipsWritable", 30000)      # capped at 25,000
    g.set("/primaryFilerQualifiedOvertimeWritable", 5000)
    assert g.get("/qualifiedTipsDeduction") == D(25000)
    assert g.get("/qualifiedOvertimeDeduction") == D(5000)
    assert g.get("/schedule1ATotalDeductions") == D(30000)
    assert g.get("/taxableIncome") == D(3567)               # 49,667 - 16,100 - 30,000
    assert g.get("/totalTax") == D(358)                     # row 3,550-3,600: 10% x 3,575 = 357.50


def test_tips_overtime_and_car_loan_phaseouts():
    g = load("single-50k-no-credits")
    g.set(wages_key(g), 162400)
    assert g.get("/agi") == D(162400)                       # student loan interest fully phased out
    g.set("/primaryFilerQualifiedTipsWritable", 20000)
    g.set("/primaryFilerQualifiedOvertimeWritable", 15000)
    g.set("/carLoans", ["a"])
    g.set("/carLoans/#a/vin", "1HGCM82633A004352")
    g.set("/carLoans/#a/interestPaid", 4000)
    # 12,400 over 150,000: twelve full thousands, 1,200 off each of tips and overtime
    assert g.get("/qualifiedTipsDeduction") == D(18800)
    assert g.get("/qualifiedOvertimeDeduction") == D(11300)  # 12,500 cap less 1,200
    # 62,400 over 100,000: 63 thousands or parts, 12,600 off, nothing left
    assert g.get("/carLoanInterestDeduction") == D(0)
    assert g.get("/schedule1ATotalDeductions") == D(30100)


def test_car_loan_interest_rounds_a_partial_thousand_up_and_needs_a_vin():
    g = load("single-50k-no-credits")
    g.set(wages_key(g), 100500)
    assert g.get("/agi") == D(100500)
    g.set("/carLoans", ["a", "b"])
    g.set("/carLoans/#a/vin", "1HGCM82633A004352")
    g.set("/carLoans/#a/interestPaid", 4000)
    g.set("/carLoans/#b/interestPaid", 9000)                # no VIN, not counted
    assert g.get("/carLoanInterestTotal") == D(4000)
    assert g.get("/carLoanInterestDeduction") == D(3800)    # 500 over: one part-thousand, 200 off
    g.set(wages_key(g), 100000)
    assert g.get("/carLoanInterestDeduction") == D(4000)    # exactly at the threshold
    g.set("/carLoans/#b/vin", "1FTFW1ET5DFC10312")
    assert g.get("/carLoanInterestDeduction") == D(10000)   # 13,000 capped at 10,000


def test_senior_deduction_single():
    g = load("single-50k-no-credits")
    g.set(primary(g) + "/dateOfBirth", datetime.date(1962, 1, 1))   # treated as 65 on Dec 31, 2026
    assert g.get("/seniorDeduction") == D(6000)
    assert g.get("/standardDeduction") == D(18150)          # 16,100 + 2,050
    assert g.get("/taxableIncome") == D(25517)              # 49,667 - 18,150 - 6,000
    assert g.get("/totalTax") == D(2815)                    # 1,240 + 12% x (25,525 - 12,400)
    g.set(primary(g) + "/dateOfBirth", datetime.date(1962, 1, 2))   # one day too young
    assert g.get("/seniorDeduction") == D(0)


def test_senior_deduction_phases_out_at_six_percent():
    g = load("single-50k-no-credits")
    g.set(primary(g) + "/dateOfBirth", datetime.date(1950, 6, 1))
    g.set(wages_key(g), 125000)
    assert g.get("/agi") == D(125000)
    assert g.get("/seniorDeduction") == D(3000)             # 6,000 - 6% x 50,000
    g.set(wages_key(g), 175000)
    assert g.get("/seniorDeduction") == D(0)                # gone at 175,000


def test_ssn_not_valid_for_employment_blocks_the_deductions():
    g = load("single-50k-no-credits")
    g.set(primary(g) + "/dateOfBirth", datetime.date(1950, 6, 1))
    g.set("/primaryFilerQualifiedTipsWritable", 4000)
    assert g.get("/schedule1ATotalDeductions") == D(10000)
    g.set("/primaryFilerSsnEmploymentValidity", "notValid")
    assert g.get("/schedule1ATotalDeductions") == D(0)


def test_married_filing_separately_gets_only_car_loan_interest():
    g = load("mfs-26k-no_credits")
    assert g.get("/filingStatus") == "marriedFilingSeparately"
    g.set(primary(g) + "/dateOfBirth", datetime.date(1950, 6, 1))
    g.set("/primaryFilerQualifiedTipsWritable", 4000)
    g.set("/primaryFilerQualifiedOvertimeWritable", 4000)
    g.set("/carLoans", ["a"])
    g.set("/carLoans/#a/vin", "1HGCM82633A004352")
    g.set("/carLoans/#a/interestPaid", 1234)
    assert g.get("/qualifiedTipsDeduction") == 0
    assert g.get("/qualifiedOvertimeDeduction") == 0
    assert g.get("/seniorDeduction") == 0
    assert g.get("/schedule1ATotalDeductions") == D(1234)


def test_joint_return_counts_both_spouses():
    g = load("hsa-mfj-one-8889-v2")
    assert g.get("/filingStatus") == "marriedFilingJointly"
    g.set(primary(g) + "/dateOfBirth", datetime.date(1950, 6, 1))
    g.set(secondary(g) + "/dateOfBirth", datetime.date(1955, 6, 1))
    assert g.get("/agi") < 150000
    assert g.get("/seniorDeduction") == D(6000)              # the spouse in this return has an ITIN
    g.set(secondary(g) + "/tin", {"area": "123", "group": "00", "serial": "0778"})
    assert g.get("/seniorDeduction") == D(12000)
    g.set("/primaryFilerQualifiedOvertimeWritable", 10000)
    g.set("/secondaryFilerQualifiedOvertimeWritable", 20000)
    g.set("/primaryFilerQualifiedTipsWritable", 15000)
    g.set("/secondaryFilerQualifiedTipsWritable", 15000)
    assert g.get("/qualifiedOvertimeDeduction") == D(25000)  # joint cap
    assert g.get("/qualifiedTipsDeduction") == D(25000)      # one cap per return


def test_dependent_care_credit_rate_follows_the_2026_statute():
    """IRC 21(a)(2): 50%, down to 35% by $2,000 steps over $15,000, then down to 20% by
    $2,000 ($4,000 joint) steps over $75,000 ($150,000 joint); a part step counts."""
    import math
    for name, joint in (("single-50k-no-credits", False), ("hsa-mfj-one-8889-v2", True)):
        g = load(name)
        wages = [k for k in g._values if k.endswith("/writableWages")]
        for k in wages[1:]:
            g.set(k, 0)
        for w in [1000, 15000, 15001, 17000, 17001, 43001, 60000, 75000, 75001, 77000, 77001,
                  104999, 105001, 150000, 150001, 154000, 154001, 209999, 210001, 400000]:
            g.set(wages[0], w)
            agi = int(g.get("/agi"))
            assert agi > 0
            first = min(15, math.ceil(max(0, agi - 15000) / 2000))
            second = min(15, math.ceil(max(0, agi - (150000 if joint else 75000)) / (4000 if joint else 2000)))
            assert g.get("/cdccCareExpensesDecimalAmount") == D(50 - first - second) / 100, (name, agi)
    g = load("single-50k-no-credits")
    g.set(wages_key(g), 15000)
    assert g.get("/cdccCareExpensesDecimalAmount") == D("0.50")
    g.set(wages_key(g), 60000)
    assert g.get("/cdccCareExpensesDecimalAmount") == D("0.35")
    g.set(wages_key(g), 110000)
    assert g.get("/cdccCareExpensesDecimalAmount") == D("0.20")

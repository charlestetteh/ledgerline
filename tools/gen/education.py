"""Writes rules/additions-ty2026/educationCredits.xml. Usage: python tools/gen/education.py"""
from pathlib import Path

from xmlkit import cmp, dep, derived, dollar, if_joint, module, op, or_zero, rate, sub, switch, writable

OUT = Path(__file__).resolve().parents[2] / "rules" / "additions-ty2026" / "educationCredits.xml"

HEADER = """ Form 8863, education credits. Not part of Direct File; written for Ledgerline.
     Law: IRC 25A as amended by Public Law 119-21 for years after 2025. The dollar amounts are
     not indexed. Follows the form line by line; line numbers are those of the 2025 form.
     Assumptions:
       - Modified AGI is AGI (no foreign or possession income exclusions).
       - Qualified expenses are entered already reduced by tax-free scholarships and grants.
       - The phaseout fraction is carried at full precision instead of three decimal places,
         which the form allows ("at least three places").
       - Identification (25A(g)(1) for 2026): the student needs a Social Security number, and so
         does the taxpayer; on a joint return either spouse's number is accepted. That reading of
         the joint-return case should be checked against the 2026 Form 8863 instructions.
       - A student who is the filer or spouse is held to the same student SSN test as a dependent.
       - Whether the refundable part is barred for a filer under 24 (line 7) is answered by the
         preparer; unanswered counts as not barred, so the screens must always ask when it can apply. """

NOT_INVALID = lambda who: op("Not", op("All", op("IsComplete", dep(f"/{who}/ssnNotValidForEmployment")),
                                        dep(f"/{who}/ssnNotValidForEmployment")))
FILER_SSN = lambda who: op("All", dep(f"/{who}/tin/isSSN"), NOT_INVALID(who))

f = [
    derived("/educationCreditOptions", "Which education credit is claimed for a student",
            op("EnumOptions", "<String>americanOpportunity</String>", "<String>lifetimeLearning</String>")),
    writable("/students", "Students with education expenses (Form 8863 Part III, one page each)", "<Collection />"),
    writable("/students/*/fullName", "Student name", "<String />"),
    writable("/students/*/tin", "Student taxpayer identification number", "<TIN />"),
    writable("/students/*/creditType", "Credit claimed for this student",
             '<Enum optionsPath="/educationCreditOptions" />'),
    writable("/students/*/qualifiedExpenses", "Adjusted qualified education expenses"),
    writable("/students/*/institutionName", "Educational institution", "<String />"),
    writable("/students/*/institutionEin", "Institution's employer identification number", "<EIN />"),
    writable("/students/*/received1098T", "Received Form 1098-T for the year (line 22(2))", "<Boolean />"),
    writable("/students/*/aotcClaimedFourPriorYears", "The credit was claimed for this student in four earlier years (line 23)", "<Boolean />"),
    writable("/students/*/atLeastHalfTime", "Enrolled at least half-time in a program leading to a credential (line 24)", "<Boolean />"),
    writable("/students/*/completedFourYearsBeforeYear", "Finished the first four years of college before the year began (line 25)", "<Boolean />"),
    writable("/students/*/felonyDrugConviction", "Convicted of a felony drug offense by year end (line 26)", "<Boolean />"),
    writable("/refundableAmericanOpportunityCreditBarred", "The under-24 rule bars the refundable credit (line 7 box)", "<Boolean />"),

    derived("/students/*/hasSsn", "The student has a Social Security number", dep("../tin/isSSN")),
    derived("/students/*/wantsAmericanOpportunity", "American opportunity credit chosen",
            cmp("Equal", dep("../creditType"), '<Enum optionsPath="/educationCreditOptions">americanOpportunity</Enum>')),
    derived("/students/*/wantsLifetimeLearning", "Lifetime learning credit chosen",
            cmp("Equal", dep("../creditType"), '<Enum optionsPath="/educationCreditOptions">lifetimeLearning</Enum>')),
    derived("/students/*/meetsAmericanOpportunityTests", "Passes lines 23 to 26 and has the institution's EIN",
            op("All", op("Not", dep("../aotcClaimedFourPriorYears")), dep("../atLeastHalfTime"),
               op("Not", dep("../completedFourYearsBeforeYear")), op("Not", dep("../felonyDrugConviction")),
               op("IsComplete", dep("../institutionEin")))),
    derived("/students/*/americanOpportunityExpenses", "Expenses counted, up to $4,000 (line 27)",
            switch((op("All", dep("../wantsAmericanOpportunity"), dep("../hasSsn"), dep("../meetsAmericanOpportunityTests")),
                    op("LesserOf", dep("../qualifiedExpenses"), dollar(4000))),
                   ("else", dollar(0)))),
    derived("/students/*/tentativeAmericanOpportunityCredit", "Tentative credit for this student (line 30)",
            op("Add", op("LesserOf", dep("../americanOpportunityExpenses"), dollar(2000)),
               rate("25/100", op("GreaterOf", dollar(0), sub(dep("../americanOpportunityExpenses"), dollar(2000))))),
            "100 percent of the first $2,000 and 25 percent of the next $2,000."),
    derived("/students/*/lifetimeLearningExpenses", "Expenses counted for the lifetime learning credit (line 31)",
            switch((op("All", dep("../wantsLifetimeLearning"), dep("../hasSsn")), dep("../qualifiedExpenses")),
                   ("else", dollar(0)))),
    derived("/students/*/creditNotAllowed", "A credit was chosen for this student but a test fails",
            op("Any", op("Not", dep("../hasSsn")),
               op("All", dep("../wantsAmericanOpportunity"), op("Not", dep("../meetsAmericanOpportunityTests"))))),

    derived("/hasStudents", "The return has at least one student",
            switch((op("IsComplete", dep("/students")),
                    cmp("GreaterThan", op("CollectionSize", dep("/students")), "<Int>0</Int>")),
                   ("else", "<False />"))),
    derived("/educationCreditTaxpayerHasSsn", "The taxpayer identification test for 2026 is met",
            op("Any", FILER_SSN("primaryFiler"), op("All", dep("/isFilingStatusMFJ"), FILER_SSN("secondaryFiler")))),
    derived("/educationCreditsAllowed", "The return can claim education credits at all",
            op("All", dep("/hasStudents"), op("Not", dep("/isFilingStatusMFS")),
               op("Not", dep("/treatFilersAsDependents")), dep("/educationCreditTaxpayerHasSsn")),
            "Not married filing separately, not claimable as a dependent, taxpayer has an SSN."),
    derived("/educationCreditPhaseoutRoom", "Line 4: the upper limit less modified AGI",
            sub(if_joint(dollar(180000), dollar(90000)), dep("/agi"))),
    derived("/educationCreditPhaseoutRange", "Line 5", if_joint(dollar(20000), dollar(10000))),
    derived("/tentativeAmericanOpportunityCredit", "Line 1: tentative credit, all students",
            switch((dep("/educationCreditsAllowed"),
                    op("CollectionSum", dep("/students/*/tentativeAmericanOpportunityCredit"))),
                   ("else", dollar(0)))),
    derived("/tentativeLifetimeLearningCredit", "Line 12: 20 percent of up to $10,000 of expenses",
            switch((dep("/educationCreditsAllowed"),
                    rate("20/100", op("LesserOf", op("CollectionSum", dep("/students/*/lifetimeLearningExpenses")),
                                      dollar(10000)))),
                   ("else", dollar(0)))),
]


def phased(path, name, tentative):
    return derived(path, name, switch(
        (cmp("LessThanOrEqual", dep("/educationCreditPhaseoutRoom"), dollar(0)), dollar(0)),
        (cmp("GreaterThanOrEqual", dep("/educationCreditPhaseoutRoom"), dep("/educationCreditPhaseoutRange")), dep(tentative)),
        ("else", op("Round", op("Divide", op("Dividend", op("Multiply", dep(tentative), dep("/educationCreditPhaseoutRoom"))),
                                op("Divisors", dep("/educationCreditPhaseoutRange")))))))


f += [
    phased("/americanOpportunityCreditAfterPhaseout", "Line 7: American opportunity credit after the income limit",
           "/tentativeAmericanOpportunityCredit"),
    phased("/lifetimeLearningCreditAfterPhaseout", "Line 18: lifetime learning credit after the income limit",
           "/tentativeLifetimeLearningCredit"),
    derived("/refundableAmericanOpportunityCredit", "Line 8: refundable American opportunity credit",
            switch((op("All", op("IsComplete", dep("/refundableAmericanOpportunityCreditBarred")),
                       dep("/refundableAmericanOpportunityCreditBarred")), dollar(0)),
                   ("else", op("Round", rate("40/100", dep("/americanOpportunityCreditAfterPhaseout")))))),
    derived("/educationCreditTaxLimit", "Credit Limit Worksheet line 6",
            op("GreaterOf", dollar(0), sub(dep("/totalTentativeTax"), dep("/sched3Line1"), dep("/cdccTotalCredit"),
                                          dep("/totalEdc"), dep("/sched3Line6l"))),
            "Tax less the foreign tax, dependent care, elderly or disabled, and line 6l credits."),
    derived("/nonrefundableEducationCredits", "Line 19: nonrefundable education credits",
            op("Round", op("LesserOf",
                           op("Add", dep("/lifetimeLearningCreditAfterPhaseout"),
                              sub(dep("/americanOpportunityCreditAfterPhaseout"), dep("/refundableAmericanOpportunityCredit"))),
                           dep("/educationCreditTaxLimit")))),
    derived("/educationCreditProblem", "A student's credit was entered but cannot be allowed",
            switch((dep("/hasStudents"),
                    op("Any", cmp("GreaterThan", op("Count", dep("/students/*/creditNotAllowed")), "<Int>0</Int>"),
                       op("Not", dep("/educationCreditsAllowed")))),
                   ("else", "<False />"))),
]

OUT.write_text(module(HEADER, f))
print("wrote", OUT)
